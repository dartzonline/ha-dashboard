"""Every device in the house and what it talks through, for the moving map on the Network page.

The router's client list covers Wi-Fi. Zigbee, Z-Wave and the rest sit behind hubs, and only Home
Assistant's device registry says which: by the integration, the parent device, and the make and model
it was given. Home Assistant does not say which neighbour a mesh device is routed through, so each one
is linked to its hub and no route is invented. A radio nobody states is shown as "hub".
"""

from __future__ import annotations

import re
from typing import Any

ZWAVE = re.compile(r"z-?wave|zooz|aeotec|aeon labs|jasco|inovelli|homeseer|fibaro", re.I)
ZIGBEE = re.compile(r"zigbee|aqara|\blumi\b|philips hue|signify|third ?reality|sengled|centralite", re.I)
THREAD = re.compile(r"\bthread\b", re.I)
# Integrations that are a radio, or a hub with radios behind it.
RADIOS = {"zha": "zigbee", "deconz": "zigbee", "hue": "zigbee", "zwave_js": "zwave", "thread": "thread", "bthome": "bluetooth"}
HUBS = {"hubitat": "Hubitat", "smartthings": "SmartThings", "matter": "Matter", "homekit_controller": "HomeKit", "hue": "Hue Bridge"}
IS_HUB = re.compile(r"\b(hub|bridge|elevation|coordinator|controller)\b", re.I)
GONE = ("unavailable",)


def _name(text: Any, fallback: str) -> str:
    return str(text or fallback).strip()[:60]


def radio(platforms: set[str], links: list[str], words: str) -> str:
    """zigbee, zwave, thread, bluetooth, or hub when nothing says."""
    if "zigbee" in links:
        return "zigbee"
    for platform in platforms:
        if platform in RADIOS:
            return RADIOS[platform]
    if ZWAVE.search(words):
        return "zwave"
    if ZIGBEE.search(words):
        return "zigbee"
    return "thread" if THREAD.search(words) else "hub"


def build(states: list[dict[str, Any]], entities: dict[str, dict[str, Any]], devices: dict[str, dict[str, Any]], origins: dict[str, str], areas: dict[str, str]) -> dict[str, Any]:
    by_id = {str(entity["entity_id"]): entity for entity in states if entity.get("entity_id")}
    nodes: list[dict[str, Any]] = [{"id": "router", "name": "Router", "kind": "router", "link": None, "parent": None, "area": None}]

    # Wi-Fi: what the router says is here now.
    macs: dict[str, str] = {}
    for entity_id, entity in by_id.items():
        attributes = entity.get("attributes") or {}
        if entity_id.startswith("device_tracker.") and entity.get("state") == "home" and attributes.get("ip"):
            nodes.append({"id": entity_id, "name": _name(attributes.get("friendly_name"), entity_id), "kind": "device", "link": "wifi", "parent": "router", "area": None})
            if mac := attributes.get("mac"):
                macs[str(mac).lower()] = entity_id
    wifi = {node["id"]: node for node in nodes}

    members: dict[str, list[str]] = {}
    for entity_id, row in entities.items():
        if row.get("deviceId") and entity_id in by_id and not row.get("disabled"):
            members.setdefault(row["deviceId"], []).append(entity_id)
    live = {key for key, ids in members.items() if any(by_id[item].get("state") not in GONE for item in ids)}

    def words(key: str) -> str:
        device = devices.get(key) or {}
        return " ".join(str(part) for part in (device.get("name"), device.get("manufacturer"), device.get("model"), *members.get(key, [])) if part)

    platforms = {key: {origins[item] for item in ids if item in origins} for key, ids in members.items()}
    behind = {key for key in live if platforms[key] & (HUBS.keys() | RADIOS.keys())}
    parents = {str(devices[key]["via"]) for key in behind if (devices.get(key) or {}).get("via")}
    hubs: dict[str, str] = {}

    def add_hub(node_id: str, name: str, mac_list: list[str]) -> str:
        """A hub is on the network itself; when the router lists it, that entry becomes the hub."""
        known = next((macs[mac] for mac in mac_list if mac in macs), None)
        if known is None:
            first = name.split()[0].lower()
            known = next((key for key, node in wifi.items() if node["kind"] == "device" and first in node["name"].lower()), None) if len(first) > 4 else None
        if known:
            wifi[known].update(kind="hub", name=name)
            return known
        nodes.append({"id": node_id, "name": name, "kind": "hub", "link": "wifi", "parent": "router", "area": None})
        return node_id

    for key in sorted(behind | (parents & devices.keys())):
        device = devices.get(key) or {}
        if key in parents or (IS_HUB.search(f"{device.get('name')} {device.get('model')}") and platforms.get(key, set()) & HUBS.keys()):
            hubs[key] = add_hub(key, _name(device.get("name"), "Hub"), device.get("macs") or [])

    fallback: dict[str, str] = {}
    for key in sorted(behind - hubs.keys()):
        device = devices.get(key) or {}
        said = words(key)
        if "weather" in said.lower():
            continue  # a forecast a hub publishes, not a thing in the house
        link = radio(platforms[key], device.get("links") or [], said)
        # A Matter or HomeKit device with no hub over it is on Wi-Fi, and the router has it already.
        if link == "hub" and not device.get("via") and not platforms[key] & {"hubitat", "smartthings"}:
            continue
        parent = hubs.get(str(device.get("via")))
        if parent is None:
            platform = next(iter(sorted(platforms[key] & HUBS.keys())), None)
            brand = str(device.get("manufacturer") or said).split(" ")[0].lower()
            parent = next((hubs[hub] for hub in hubs if platform and platform in platforms.get(hub, set()) and (platform in ("hubitat", "smartthings", "hue") or brand in words(hub).lower())), None)
            if parent is None:
                label = HUBS.get(platform or "", "Home Assistant")
                parent = fallback.get(label) or fallback.setdefault(label, add_hub(f"hub:{label}", label, []))
        ids = members[key]
        area = next((areas.get(entities[item].get("areaId") or "") for item in ids if entities[item].get("areaId")), None)
        name = _name(device.get("name") or (by_id[ids[0]].get("attributes") or {}).get("friendly_name"), "Device")
        nodes.append({"id": key, "name": name, "kind": "device", "link": link, "parent": parent, "area": area})
    counts: dict[str, int] = {}
    for node in nodes:
        if node["kind"] != "router":
            counts[node["link"]] = counts.get(node["link"], 0) + 1
    return {"nodes": nodes, "counts": counts}

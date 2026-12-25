"""New-device discovery: finds devices added to Home Assistant and asks before putting them on the panel.

Runs in the add-on, so a device added while every tablet is asleep is still noticed. Every few
minutes it groups entities by their registry device and picks each device's main control (its
light, switch, lock and so on); diagnostics, settings and hidden entities never count. A device
not seen before becomes a *pending* proposal with a suggested page. Nothing reaches the dashboard
until someone approves it on the panel. Approved tiles are kept here, apart from the saved layout,
and laid over it by the browser.

It also keeps its own record of when each entity went offline or disappeared, since Home Assistant
resets `last_changed` on every restart. The panel uses it to ask whether a tile for a device that has
been gone a while should be removed.

On the very first run every device already in Home Assistant is recorded as known, so only
devices added from then on are proposed (the Configure panel's "New devices" tab still lists
older ones that were never placed).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from .atomic import write_text_atomic
from . import hatch, heartbeat

logger = logging.getLogger(__name__)

CHECK_INTERVAL_S = 300.0
FIRST_CHECK_AFTER_S = 60.0
SECTIONS = ("home", "climate", "security", "lights", "appliances", "roborock", "scenes")

# Which entity speaks for a device, best first.
_PRIMARY_ORDER = ("climate", "lock", "vacuum", "cover", "light", "fan", "media_player", "switch", "binary_sensor", "sensor")
_SECURITY_CLASSES = {"door", "garage_door", "window", "opening", "moisture", "motion", "occupancy", "presence"}
_LIGHT_TERMS = ("light", "lamp", "sconce", "chandelier", "christmas", "xmas", "tree", "holiday", "string")
_APPLIANCE_TERMS = ("washer", "dryer", "dishwasher", "fridge", "refrigerator", "freezer", "oven", "microwave", "kettle", "coffee", "printer", "heater", "humidifier")
_FESTIVE = re.compile(r"christmas|xmas|holiday|tree", re.I)


def _name(entity: dict[str, Any]) -> str:
    return str((entity.get("attributes") or {}).get("friendly_name") or entity.get("entity_id"))


def suggest(entity: dict[str, Any]) -> dict[str, str] | None:
    """Page, tile kind and icon for a device's main entity; None when it is not tile material."""
    entity_id = str(entity.get("entity_id"))
    domain = entity_id.split(".")[0]
    attributes = entity.get("attributes") or {}
    device_class = str(attributes.get("device_class") or "")
    haystack = f"{entity_id} {_name(entity)}".lower()
    if domain == "light":
        # The rest of the gadget speaks for it instead: the Hatch's night light, the Echo Show's speaker.
        if hatch.is_gadget_part(entity_id) or (hatch.is_hatch_light(entity_id) and entity_id.endswith("_clock_display")):
            return None
        return {"sectionId": "lights", "kind": "toggle", "icon": "sparkles" if _FESTIVE.search(haystack) else "lightbulb"}
    if domain == "lock":
        return {"sectionId": "security", "kind": "lock", "icon": "lock"}
    if domain == "climate":
        return {"sectionId": "climate", "kind": "thermostat", "icon": "thermometer"}
    if domain == "vacuum":
        return {"sectionId": "roborock", "kind": "vacuum", "icon": "bot"}
    if domain == "media_player":
        return {"sectionId": "appliances", "kind": "toggle", "icon": "tv"}
    if domain == "fan":
        return {"sectionId": "appliances", "kind": "toggle", "icon": "wind"}
    if domain == "cover":
        garage = device_class in ("garage", "gate") or "garage" in haystack or "gate" in haystack
        return {"sectionId": "security" if garage else "lights", "kind": "sensor" if garage else "toggle", "icon": "warehouse" if garage else "door-open"}
    if domain == "switch":
        if _FESTIVE.search(haystack):
            return {"sectionId": "lights", "kind": "toggle", "icon": "sparkles"}
        if any(term in haystack for term in _LIGHT_TERMS):
            return {"sectionId": "lights", "kind": "toggle", "icon": "lamp"}
        if any(term in haystack for term in _APPLIANCE_TERMS):
            return {"sectionId": "appliances", "kind": "toggle", "icon": "washing-machine"}
        # A plug or outlet of unknown use: Appliances is the likeliest home; the prompt lets it be moved.
        return {"sectionId": "appliances", "kind": "toggle", "icon": "circle-dot"}
    if domain == "binary_sensor" and device_class in _SECURITY_CLASSES:
        icon = "droplets" if device_class == "moisture" else "scan" if device_class in ("motion", "occupancy", "presence") else "door-open"
        return {"sectionId": "security", "kind": "sensor", "icon": icon}
    if domain == "sensor" and device_class in ("temperature", "humidity"):
        return {"sectionId": "climate", "kind": "sensor", "icon": "thermometer" if device_class == "temperature" else "droplets"}
    return None


def devices(states: list[dict[str, Any]], registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Device key -> its main entity and suggestion. Entities with no device are their own key."""
    meta = registry.get("entities") or {}
    areas = registry.get("areas") or {}
    groups: dict[str, list[dict[str, Any]]] = {}
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        row = meta.get(entity_id)
        if row is None or row.get("disabled") or row.get("hidden") or row.get("category"):
            continue
        if entity.get("state") == "unavailable":
            continue
        groups.setdefault(row.get("deviceId") or entity_id, []).append(entity)
    found: dict[str, dict[str, Any]] = {}
    for key, members in groups.items():
        rank = {entity_id_domain: index for index, entity_id_domain in enumerate(_PRIMARY_ORDER)}
        candidates = sorted(
            (entity for entity in members if suggest(entity)),
            key=lambda entity: (rank.get(str(entity["entity_id"]).split(".")[0], 99), str(entity["entity_id"])),
        )
        if not candidates:
            continue
        primary = candidates[0]
        area_id = (meta.get(str(primary["entity_id"])) or {}).get("areaId")
        found[key] = {
            "key": key,
            "entityId": str(primary["entity_id"]),
            "label": _name(primary),
            "area": areas.get(area_id) if area_id else None,
            "festive": bool(_FESTIVE.search(f"{primary['entity_id']} {_name(primary)}")),
            **suggest(primary),  # type: ignore[arg-type]
        }
    return found


class Discovery:
    def __init__(
        self,
        store_path: Path,
        get_states: Callable[[], Awaitable[list[dict[str, Any]]]],
        get_registry: Callable[[], Awaitable[dict[str, Any]]],
        notify: Callable[[str, str], Awaitable[Any]] | None = None,
    ) -> None:
        self._path = store_path
        self._get_states = get_states
        self._get_registry = get_registry
        self._notify = notify
        self._lock = asyncio.Lock()
        self.last_error: str | None = None

    # --- storage ---------------------------------------------------------------------

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("baselined", False)
        data.setdefault("known", [])
        data.setdefault("pending", [])
        data.setdefault("tiles", [])
        data.setdefault("offline", {})  # entity id -> when it went unavailable or disappeared
        data.setdefault("seen", [])
        data.setdefault("hidden", [])  # tiles removed from the dashboard as gone
        data.setdefault("keep", {})  # entity id -> do not ask about it again before this time
        return data

    def _save(self, data: dict[str, Any]) -> None:
        write_text_atomic(self._path, json.dumps(data, indent=1))

    def snapshot(self) -> dict[str, Any]:
        data = self._load()
        return {
            "pending": data["pending"], "tiles": data["tiles"], "offline": data["offline"],
            "hidden": data["hidden"], "keep": data["keep"], "lastError": self.last_error,
        }

    @staticmethod
    def _track_offline(data: dict[str, Any], states: list[dict[str, Any]], moment: float) -> None:
        present = {str(entity.get("entity_id")): entity.get("state") for entity in states}
        offline = {key: value for key, value in data["offline"].items() if present.get(key, "missing") in ("unavailable", "missing")}
        for entity_id, state in present.items():
            if state == "unavailable":
                offline.setdefault(entity_id, moment)
        for entity_id in data["seen"]:
            if entity_id not in present:
                offline.setdefault(entity_id, moment)
        data["offline"] = offline
        # Remembered while gone, so a deleted entity keeps its "gone since" until someone decides.
        data["seen"] = sorted(set(present) | set(offline))

    # --- the check ------------------------------------------------------------------

    async def check_once(self, now: float | None = None) -> list[dict[str, Any]]:
        """Records unseen devices as pending; returns the ones new this time."""
        states, registry = await asyncio.gather(self._get_states(), self._get_registry())
        found = devices(states, registry)
        moment = now if now is not None else time.time()
        async with self._lock:
            data = self._load()
            if states:  # an empty read is Home Assistant starting, not every device vanishing
                self._track_offline(data, states, moment)
            known = set(data["known"])
            if not data["baselined"]:
                data["known"] = sorted(found)
                data["baselined"] = True
                self._save(data)
                return []
            fresh = [
                {**proposal, "foundAt": now if now is not None else time.time()}
                for key, proposal in sorted(found.items())
                if key not in known
            ]
            if not fresh:
                self._save(data)
                return []
            data["known"] = sorted(known | {item["key"] for item in fresh})
            data["pending"] = data["pending"] + fresh
            self._save(data)
        if self._notify:
            names = ", ".join(item["label"] for item in fresh[:3]) + (f" and {len(fresh) - 3} more" if len(fresh) > 3 else "")
            try:
                await self._notify("New device found", f"{names}. Approve it on the Home Panel to add it to the dashboard.")
            except Exception:
                logger.warning("Could not send the new-device notification", exc_info=True)
        return fresh

    async def run(self) -> None:
        await asyncio.sleep(FIRST_CHECK_AFTER_S)
        while True:
            try:
                await self.check_once()
                self.last_error = None
                heartbeat.beat("discovery")
            except asyncio.CancelledError:
                raise
            except Exception as error:
                self.last_error = str(error)
                logger.warning("Device discovery check failed: %s", error)
            await asyncio.sleep(CHECK_INTERVAL_S)

    # --- decisions ------------------------------------------------------------------

    async def approve(self, key: str, section_id: str, label: str | None = None) -> dict[str, Any]:
        if section_id not in SECTIONS:
            raise ValueError(f"Unknown page: {section_id}")
        async with self._lock:
            data = self._load()
            item = next((entry for entry in data["pending"] if entry.get("key") == key), None)
            if item is None:
                raise KeyError(key)
            data["pending"] = [entry for entry in data["pending"] if entry.get("key") != key]
            tile = {"entityId": item["entityId"], "label": (label or item["label"]).strip()[:60] or item["label"], "kind": item["kind"], "icon": item["icon"], "sectionId": section_id}
            data["tiles"] = [entry for entry in data["tiles"] if entry.get("entityId") != tile["entityId"]] + [tile]
            self._save(data)
            return tile

    async def dismiss(self, key: str) -> None:
        async with self._lock:
            data = self._load()
            data["pending"] = [entry for entry in data["pending"] if entry.get("key") != key]
            self._save(data)

    async def remove_tile(self, entity_id: str) -> None:
        async with self._lock:
            data = self._load()
            data["tiles"] = [entry for entry in data["tiles"] if entry.get("entityId") != entity_id]
            self._save(data)

    async def hide(self, entity_id: str, hidden: bool = True) -> None:
        """Takes a gone device's tile off the dashboard (or puts it back, for Undo)."""
        async with self._lock:
            data = self._load()
            rest = [item for item in data["hidden"] if item != entity_id]
            data["hidden"] = rest + [entity_id] if hidden else rest
            self._save(data)

    async def keep(self, entity_id: str, days: float = 30, now: float | None = None) -> None:
        async with self._lock:
            data = self._load()
            data["keep"][entity_id] = (now if now is not None else time.time()) + days * 86400
            self._save(data)

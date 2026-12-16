"""The System page: how the whole setup is doing, in one read.

`summarize()` is pure: it takes what was gathered (states, registry, versions, the connection,
discovery, disk use, loop heartbeats) and returns the page with a list of things that need
attention. `build_router()` gathers those inputs, tolerating any one of them failing, and caches
the answer for a minute.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import APIRouter

from . import heartbeat

logger = logging.getLogger(__name__)

CACHE_S = 60.0
HISTORY_CACHE_S = 6 * 3600.0
LOW_BATTERY = 20.0
RECENT_OFFLINE_S = 7 * 86400.0
WANT_HISTORY_DAYS = 90
STARTED_AT = time.time()

CORE_UPDATES = {
    "core": "update.home_assistant_core_update",
    "supervisor": "update.home_assistant_supervisor_update",
    "os": "update.home_assistant_operating_system_update",
}
# Batteries that charge themselves or are not the house's to change: phones, the tablet, the car, the vacuum.
_NOT_HOUSE_BATTERY = re.compile(r"phone|ipad|pixel|galaxy|tablet|dashboard|battery_level|volvo|tesla|vehicle|car_|roborock|vacuum|watch", re.I)
# Connectivity sensors that are about an accessory being fitted, not a device being online.
_NOT_ONLINE_SENSOR = re.compile(r"attached|mop|water_box|dock|remote_ui", re.I)


def _name(entity: dict[str, Any]) -> str:
    return str((entity.get("attributes") or {}).get("friendly_name") or entity.get("entity_id", ""))


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def _update_name(entity: dict[str, Any]) -> str:
    attributes = entity.get("attributes") or {}
    title = attributes.get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()
    return re.sub(r"\s+(update|firmware( update)?)$", "", _name(entity), flags=re.I).strip() or _name(entity)


def _update_kind(entity: dict[str, Any]) -> str:
    entity_id = str(entity.get("entity_id"))
    if entity_id in CORE_UPDATES.values():
        return "system"
    if (entity.get("attributes") or {}).get("device_class") == "firmware" or "firmware" in entity_id:
        return "firmware"
    return "software"


def _device_name(entities: list[dict[str, Any]]) -> str:
    """The words every entity of a device starts with ("Porch light Button 1" + "Porch light Battery" -> "Porch light")."""
    names = [_name(entity).split() for entity in entities]
    if not names:
        return ""
    common: list[str] = []
    for words in zip(*names):
        if all(word.lower() == words[0].lower() for word in words):
            common.append(words[0])
        else:
            break
    return " ".join(common) if len(names) > 1 and common else " ".join(names[0])


def versions(states_by_id: dict[str, dict[str, Any]], about: dict[str, Any] | None, ha_config: dict[str, Any] | None) -> dict[str, Any]:
    found: dict[str, Any] = {"addon": about or None}
    for key, entity_id in CORE_UPDATES.items():
        entity = states_by_id.get(entity_id)
        if entity is None:
            found[key] = None
            continue
        attributes = entity.get("attributes") or {}
        found[key] = {
            "installed": attributes.get("installed_version"),
            "latest": attributes.get("latest_version"),
            "updateAvailable": entity.get("state") == "on",
        }
    if found["core"] is None and (ha_config or {}).get("version"):
        found["core"] = {"installed": ha_config["version"], "latest": None, "updateAvailable": False}  # type: ignore[index]
    return found


def pending_updates(states: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        if not entity_id.startswith("update.") or entity.get("state") != "on":
            continue
        attributes = entity.get("attributes") or {}
        rows.append({
            "entityId": entity_id,
            "name": _update_name(entity),
            "installed": attributes.get("installed_version"),
            "latest": attributes.get("latest_version"),
            "kind": _update_kind(entity),
        })
    order = {"system": 0, "firmware": 1, "software": 2}
    return sorted(rows, key=lambda row: (order[row["kind"]], row["name"].lower()))


def low_batteries(states: list[dict[str, Any]], ignored: set[str] = frozenset()) -> list[dict[str, Any]]:  # type: ignore[assignment]
    rows = []
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        attributes = entity.get("attributes") or {}
        if attributes.get("device_class") != "battery" or entity_id in ignored:
            continue
        if _NOT_HOUSE_BATTERY.search(f"{entity_id} {_name(entity)}"):
            continue
        if entity_id.startswith("sensor.") and attributes.get("unit_of_measurement") == "%":
            level = _number(entity.get("state"))
            if level is not None and level <= LOW_BATTERY:
                rows.append({"entityId": entity_id, "name": re.sub(r"\s+battery$", "", _name(entity), flags=re.I), "level": level})
        elif entity_id.startswith("binary_sensor.") and entity.get("state") == "on":
            rows.append({"entityId": entity_id, "name": re.sub(r"\s+battery$", "", _name(entity), flags=re.I), "level": None})
    # Known levels worst first, then the sensors that only say "low".
    return sorted(rows, key=lambda row: (row["level"] is None, row["level"] or 0.0, row["name"].lower()))


def offline_devices(
    states: list[dict[str, Any]],
    registry: dict[str, Any] | None,
    tile_ids: set[str],
    offline_since: dict[str, float],
    ignored: set[str],
    now: float,
) -> dict[str, Any]:
    """Devices that are not answering, one row per device.

    A device counts when every one of its entities is unavailable, when a tile on the dashboard is
    unavailable, or when its connectivity sensor says it is off. Rows that went offline within the
    last week, or are on the dashboard, are "recent" and count as needing attention; long-dead ones
    are listed apart so they read as a tidy-up job rather than an alarm.
    """
    meta: dict[str, dict[str, Any]] = (registry or {}).get("entities") or {}
    by_device: dict[str, list[dict[str, Any]]] = {}
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        row = meta.get(entity_id) or {}
        if row.get("disabled") or entity_id in ignored:
            continue
        key = row.get("deviceId") or entity_id
        by_device.setdefault(key, []).append(entity)

    found: dict[str, dict[str, Any]] = {}

    def add(key: str, members: list[dict[str, Any]], reason: str) -> None:
        if key in found:
            return
        ids = [str(entity.get("entity_id")) for entity in members]
        since_values = [offline_since[item] for item in ids if item in offline_since]
        since = min(since_values) if since_values else None
        on_dashboard = any(item in tile_ids for item in ids)
        found[key] = {
            "key": key,
            "name": _device_name(members),
            "entityIds": ids[:8],
            "reason": reason,
            "since": since,
            "onDashboard": on_dashboard,
            "recent": on_dashboard or reason == "disconnected" or since is None or now - since < RECENT_OFFLINE_S,
        }

    for key, members in by_device.items():
        primary = [entity for entity in members if not (meta.get(str(entity.get("entity_id"))) or {}).get("category")] or members
        has_device = bool((meta.get(str(members[0].get("entity_id"))) or {}).get("deviceId"))
        tiles_down = [entity for entity in members if entity.get("entity_id") in tile_ids and entity.get("state") == "unavailable"]
        if tiles_down:
            add(key, members, "unavailable")
        elif has_device and all(entity.get("state") == "unavailable" for entity in primary):
            add(key, members, "unavailable")
    for entity in states:
        attributes = entity.get("attributes") or {}
        entity_id = str(entity.get("entity_id", ""))
        if (
            entity_id.startswith("binary_sensor.") and attributes.get("device_class") == "connectivity"
            and entity.get("state") == "off" and entity_id not in ignored and not _NOT_ONLINE_SENSOR.search(entity_id)
        ):
            key = (meta.get(entity_id) or {}).get("deviceId") or entity_id
            add(key, by_device.get(key) or [entity], "disconnected")

    rows = sorted(found.values(), key=lambda row: (not row["onDashboard"], -(row["since"] or now), row["name"].lower()))
    return {
        "recent": [row for row in rows if row["recent"]],
        "longOffline": [row for row in rows if not row["recent"]],
    }


def loops(beats: dict[str, float], now: float, started_at: float) -> list[dict[str, Any]]:
    rows = []
    for name, every in heartbeat.EXPECTED_EVERY_S.items():
        last = beats.get(name)
        late = now - last > every * 3 if last is not None else now - started_at > every * 3 + 120
        rows.append({"name": name, "label": heartbeat.LABELS.get(name, name), "lastRun": last, "everySeconds": every, "late": late})
    return rows


@dataclass
class Inputs:
    states: list[dict[str, Any]]
    registry: dict[str, Any] | None
    about: dict[str, Any] | None
    health: dict[str, Any] | None
    ha_config: dict[str, Any] | None
    discovery: dict[str, Any] | None
    history_oldest: float | None
    disk: tuple[int, int, int] | None  # total, used, free bytes
    files: list[dict[str, Any]]
    beats: dict[str, float]
    tile_ids: set[str]
    ignored: set[str]
    now: float
    started_at: float = STARTED_AT
    states_failed: bool = False


def summarize(inputs: Inputs) -> dict[str, Any]:
    by_id = {str(entity.get("entity_id")): entity for entity in inputs.states}
    attention: list[dict[str, str]] = []

    health = inputs.health or {}
    ha = health.get("home_assistant") or {}
    connection = {
        "configured": bool(ha.get("configured", True)),
        "connected": bool(ha.get("connected")),
        "authFailed": bool(ha.get("auth_failed")),
        "statesOk": not inputs.states_failed,
    }
    if connection["authFailed"]:
        attention.append({"id": "connection", "tab": "overview", "text": "Home Assistant is refusing the panel's token"})
    elif not connection["connected"] or inputs.states_failed:
        attention.append({"id": "connection", "tab": "overview", "text": "Live updates from Home Assistant are disconnected"})

    found_versions = versions(by_id, inputs.about, inputs.ha_config)
    system_updates = [label for key, label in (("core", "Home Assistant"), ("supervisor", "Supervisor"), ("os", "Operating system")) if (found_versions.get(key) or {}).get("updateAvailable")]
    updates = pending_updates(inputs.states)
    if updates:
        names = ", ".join(row["name"] for row in updates[:3]) + (f" and {len(updates) - 3} more" if len(updates) > 3 else "")
        attention.append({"id": "updates", "tab": "updates", "text": f"{len(updates)} update{'s' if len(updates) != 1 else ''} waiting: {names}"})

    offline_since = {key: float(value) for key, value in ((inputs.discovery or {}).get("offline") or {}).items() if _number(value) is not None}
    offline = offline_devices(inputs.states, inputs.registry, inputs.tile_ids, offline_since, inputs.ignored, inputs.now)
    if offline["recent"]:
        count = len(offline["recent"])
        attention.append({"id": "offline", "tab": "devices", "text": f"{count} device{'s' if count != 1 else ''} offline"})

    batteries = low_batteries(inputs.states, inputs.ignored)
    if batteries:
        worst = batteries[0]
        level = f" ({worst['level']:.0f}%)" if worst["level"] is not None else ""
        more = f" and {len(batteries) - 1} more" if len(batteries) > 1 else ""
        attention.append({"id": "batteries", "tab": "devices", "text": f"Low battery: {worst['name']}{level}{more}"})

    days = None if inputs.history_oldest is None else max(0.0, (inputs.now - inputs.history_oldest) / 86400)
    recorder = {
        "days": round(days, 1) if days is not None else None,
        "oldest": inputs.history_oldest,
        "short": days is not None and days < WANT_HISTORY_DAYS - 5,
        "hint": "To keep 90 days, add  recorder: purge_keep_days: 90  to Home Assistant's configuration.yaml and restart it.",
    }

    discovery = inputs.discovery or {}
    discovery_row = {
        "available": inputs.discovery is not None,
        "lastError": discovery.get("lastError"),
        "pending": len(discovery.get("pending") or []),
        "tiles": len(discovery.get("tiles") or []),
    }
    if discovery_row["lastError"]:
        attention.append({"id": "discovery", "tab": "overview", "text": "The new-device check is failing"})

    storage: dict[str, Any] = {"files": inputs.files, "ownBytes": sum(int(row.get("bytes", 0)) for row in inputs.files)}
    if inputs.disk:
        total, used, free = inputs.disk
        storage.update(totalBytes=total, usedBytes=used, freeBytes=free)
        if free < 500 * 1024 * 1024 or (total and free / total < 0.05):
            attention.append({"id": "disk", "tab": "overview", "text": "The add-on's disk is nearly full"})

    loop_rows = loops(inputs.beats, inputs.now, inputs.started_at)
    late = [row["label"] for row in loop_rows if row["late"]]
    if late and connection["configured"]:
        attention.append({"id": "loops", "tab": "overview", "text": f"Not running on time: {', '.join(late)}"})

    count = len(attention)
    return {
        "headline": "All systems normal" if not count else f"{count} thing{'s' if count != 1 else ''} need{'s' if count == 1 else ''} attention",
        "attention": attention,
        "checkedAt": inputs.now,
        "versions": found_versions,
        "systemUpdates": system_updates,
        "updates": updates,
        "connection": connection,
        "offline": offline,
        "batteries": batteries,
        "recorder": recorder,
        "discovery": discovery_row,
        "storage": storage,
        "loops": loop_rows,
    }


# --- gathering -----------------------------------------------------------------------------


def data_files(data_dir: Path) -> list[dict[str, Any]]:
    rows = []
    try:
        for path in data_dir.iterdir():
            if path.is_file() and path.suffix in (".json", ".jsonl"):
                rows.append({"name": path.name, "bytes": path.stat().st_size})
    except OSError:
        return []
    return sorted(rows, key=lambda row: -row["bytes"])


def disk_usage(data_dir: Path) -> tuple[int, int, int] | None:
    try:
        usage = shutil.disk_usage(data_dir)
    except OSError:
        return None
    return usage.total, usage.used, usage.free


def oldest_history_point(rows: Any) -> float | None:
    """The first change in a history response (asked for with skip_initial_state)."""
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], list) or not rows[0]:
        return None
    first = rows[0][0]
    stamp = (first.get("last_changed") or first.get("last_updated")) if isinstance(first, dict) else None
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def tile_ids_from(overrides: dict[str, Any], discovery: dict[str, Any] | None) -> set[str]:
    ids: set[str] = set()
    for section in overrides.get("sections") or []:
        for tile in (section or {}).get("tiles") or []:
            if isinstance(tile, dict) and isinstance(tile.get("entityId"), str):
                ids.add(tile["entityId"])
    for tile in (discovery or {}).get("tiles") or []:
        if isinstance(tile, dict) and isinstance(tile.get("entityId"), str):
            ids.add(tile["entityId"])
    hidden = set((discovery or {}).get("hidden") or [])
    return ids - hidden


@dataclass
class Sources:
    get_states: Callable[[], Awaitable[list[dict[str, Any]]]]
    get_registry: Callable[[], Awaitable[dict[str, Any]]]
    get_about: Callable[[], dict[str, Any]]
    get_health: Callable[[], Awaitable[dict[str, Any]]]
    get_ha_config: Callable[[], Awaitable[dict[str, Any]]]
    get_discovery: Callable[[], dict[str, Any]]
    get_overrides: Callable[[], dict[str, Any]]
    raw_get: Callable[[str], Awaitable[Any]]  # GET a Home Assistant path, returning an httpx-like response
    data_dir: Path


async def _quietly(awaitable: Awaitable[Any], what: str) -> Any:
    try:
        return await asyncio.wait_for(awaitable, timeout=20)
    except Exception as error:  # noqa: BLE001 - one part failing must not blank the page
        logger.info("System page: %s unavailable: %s", what, error)
        return None


def build_router(sources: Sources) -> APIRouter:
    router = APIRouter(tags=["system"])
    cache: dict[str, Any] = {"at": 0.0, "body": None, "history": None, "history_at": 0.0}
    lock = asyncio.Lock()

    async def history_oldest(now: float) -> float | None:
        if cache["history"] is not None and now - cache["history_at"] < HISTORY_CACHE_S:
            return cache["history"]
        start = datetime.fromtimestamp(now, timezone.utc) - timedelta(days=400)
        end = datetime.fromtimestamp(now, timezone.utc)
        path = (
            f"/api/history/period/{start.isoformat()}?filter_entity_id=sun.sun&end_time={end.isoformat()}"
            "&minimal_response&no_attributes&skip_initial_state"
        ).replace("+", "%2B")
        response = await _quietly(sources.raw_get(path), "history")
        if response is None or getattr(response, "status_code", 0) != 200:
            return cache["history"]
        oldest = oldest_history_point(response.json())
        if oldest is not None:
            cache.update(history=oldest, history_at=now)
        return oldest

    async def gather() -> dict[str, Any]:
        now = time.time()
        states, registry, health, ha_config, oldest = await asyncio.gather(
            _quietly(sources.get_states(), "states"),
            _quietly(sources.get_registry(), "registry"),
            _quietly(sources.get_health(), "health"),
            _quietly(sources.get_ha_config(), "config"),
            history_oldest(now),
        )
        try:
            about = sources.get_about()
        except Exception:  # noqa: BLE001
            about = None
        try:
            discovery = sources.get_discovery()
        except Exception:  # noqa: BLE001
            discovery = None
        overrides = sources.get_overrides()
        return summarize(Inputs(
            states=states or [],
            states_failed=states is None,
            registry=registry,
            about=about,
            health=health,
            ha_config=ha_config,
            discovery=discovery,
            history_oldest=oldest,
            disk=disk_usage(sources.data_dir),
            files=data_files(sources.data_dir),
            beats=heartbeat.snapshot(),
            tile_ids=tile_ids_from(overrides, discovery),
            ignored=set(overrides.get("ignoredEntityIds") or []),
            now=now,
        ))

    @router.get("/api/system")
    async def system(fresh: bool = False) -> dict[str, Any]:
        """The health of the whole setup, for the System page. Cached for a minute."""
        async with lock:
            if fresh or cache["body"] is None or time.time() - cache["at"] > CACHE_S:
                cache["body"] = await gather()
                cache["at"] = time.time()
            return cache["body"]

    return router

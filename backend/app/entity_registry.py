"""Phase 0 of docs/auto-entity-discovery.md: registry metadata over the WebSocket API.

`/api/states` (ha_client.py) never exposes `entity_category`, `area_id`, or `disabled_by`/
`hidden_by` -- those live in Home Assistant's registries, reachable only over the WebSocket API.
This module fetches and joins the three registries needed to tell "a diagnostic RSSI sensor" apart
from "a tile worth showing", which is the actual hard part of automatic entity discovery. Nothing
here changes the dashboard yet -- see the design doc for the phases that build on it.
"""

import asyncio
import time
from typing import Any

from .event_bridge import EventBridge

CACHE_TTL_S = 300.0


class RegistrySnapshot:
    """A joined, minimal view of entity/device/area registries, cached in memory."""

    def __init__(self, bridge: EventBridge) -> None:
        self._bridge = bridge
        self._cached_at = 0.0
        self._entities: dict[str, dict[str, Any]] = {}
        self._areas: dict[str, str] = {}
        # Which integration each entity comes from (its config entry), for spotting a silent hub.
        self.origins: dict[str, str] = {}
        # Make, model, parent and radio of each device. Kept here, never sent whole: it holds addresses.
        self.devices: dict[str, dict[str, Any]] = {}
        # The name of each entity's integration, such as "hubitat".
        self.platforms: dict[str, str] = {}
        # Every browser tab asks for the registry on load, and on a cold start they all arrive
        # together with an empty cache. Without this each one would fire its own three registry
        # requests at Home Assistant instead of sharing the first refresh.
        self._refresh_lock: asyncio.Lock | None = None

    def _fresh(self, now: float) -> bool:
        return self._cached_at > 0 and now - self._cached_at < CACHE_TTL_S

    async def get(self) -> dict[str, Any]:
        now = time.time()
        if self._fresh(now):
            return {"entities": self._entities, "areas": self._areas}
        if self._refresh_lock is None:
            # Created lazily so the snapshot can be constructed at import time, before any loop.
            self._refresh_lock = asyncio.Lock()
        async with self._refresh_lock:
            # Re-check: whoever held the lock before us may have just refreshed.
            if not self._fresh(time.time()):
                await self._refresh()
                self._cached_at = time.time()
        return {"entities": self._entities, "areas": self._areas}

    async def _refresh(self) -> None:
        # The three registries are independent; fetching them concurrently costs one round trip
        # instead of three on the same socket.
        entity_rows, device_rows, area_rows = await asyncio.gather(
            *(self._bridge.send_command(f"config/{kind}_registry/list") for kind in ("entity", "device", "area"))
        )

        areas: dict[str, str] = {}
        for row in area_rows if isinstance(area_rows, list) else []:
            if not isinstance(row, dict):
                continue
            area_id = row.get("area_id")
            name = row.get("name")
            if isinstance(area_id, str) and isinstance(name, str):
                areas[area_id] = name

        device_areas: dict[str, str | None] = {}
        devices: dict[str, dict[str, Any]] = {}
        for row in device_rows if isinstance(device_rows, list) else []:
            if not isinstance(row, dict):
                continue
            device_id = row.get("id")
            if isinstance(device_id, str):
                area_id = row.get("area_id")
                device_areas[device_id] = area_id if isinstance(area_id, str) else None
                links = [pair for pair in row.get("connections") or [] if isinstance(pair, list) and len(pair) == 2]
                devices[device_id] = {
                    "name": row.get("name_by_user") or row.get("name"), "manufacturer": row.get("manufacturer"), "model": row.get("model"),
                    "via": row.get("via_device_id"), "links": [str(kind) for kind, _ in links],
                    "macs": [str(address).lower() for kind, address in links if kind == "mac"],
                }

        entities: dict[str, dict[str, Any]] = {}
        origins: dict[str, str] = {}
        platforms: dict[str, str] = {}
        for row in entity_rows if isinstance(entity_rows, list) else []:
            if not isinstance(row, dict):
                continue
            entity_id = row.get("entity_id")
            if not isinstance(entity_id, str):
                continue
            origin = row.get("config_entry_id")
            if isinstance(origin, str):
                origins[entity_id] = origin
            if isinstance(row.get("platform"), str):
                platforms[entity_id] = row["platform"]
            device_id = row.get("device_id")
            area_id = row.get("area_id")
            if not isinstance(area_id, str) and isinstance(device_id, str):
                area_id = device_areas.get(device_id)
            entities[entity_id] = {
                "areaId": area_id if isinstance(area_id, str) else None,
                "category": row.get("entity_category"),
                "disabled": row.get("disabled_by") is not None,
                "hidden": row.get("hidden_by") is not None,
                "deviceId": device_id if isinstance(device_id, str) else None,
            }

        self._entities = entities
        self.origins = origins
        self.devices = devices
        self.platforms = platforms
        self._areas = areas

"""Switches that run from sunset to sunrise: the Christmas lights on the lawn's two-outlet plug.

Driven by Home Assistant's `sun.sun` once a minute. While the sun is down a switch that is off is
switched back on. They are switched off once at sunrise (or at the first look after a restart in
daylight), so switching one on by hand during the day is left alone.
"""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

DEFAULT_SWITCHES = ("switch.smart_outdoor_plug_switch_1", "switch.smart_outdoor_plug_switch_2")


def switches_from_overrides(overrides: dict[str, Any]) -> list[str]:
    raw = overrides.get("sunsetSwitches")
    if not isinstance(raw, list):
        return list(DEFAULT_SWITCHES)
    return [item for item in raw if isinstance(item, str) and item.startswith("switch.")]


class SunSwitches:
    def __init__(self, call_service: Callable[[str, str, dict[str, Any]], Awaitable[Any]]) -> None:
        self._call_service = call_service
        self._sun: str | None = None  # where the sun was at the last look
        self._owed_off: set[str] = set()

    async def tick(self, states: list[dict[str, Any]], overrides: dict[str, Any]) -> None:
        by_id = {str(entity.get("entity_id")): entity.get("state") for entity in states}
        sun = by_id.get("sun.sun")
        if sun not in ("above_horizon", "below_horizon"):
            return
        switches = switches_from_overrides(overrides)
        if sun == "above_horizon" and self._sun != sun:
            self._owed_off = set(switches)
        elif sun == "below_horizon":
            self._owed_off.clear()
        self._sun = sun
        for entity_id in switches:
            state = by_id.get(entity_id)
            if sun == "below_horizon" and state == "off":
                await self._switch("turn_on", entity_id)
            elif entity_id in self._owed_off and state in ("on", "off"):
                # Still owed while the plug is unreachable, so it goes off when it comes back.
                if state == "off" or await self._switch("turn_off", entity_id):
                    self._owed_off.discard(entity_id)

    async def _switch(self, service: str, entity_id: str) -> bool:
        try:
            await self._call_service("switch", service, {"entity_id": entity_id})
            return True
        except Exception:
            logger.warning("Sunset switches: %s failed for %s", service, entity_id, exc_info=True)
            return False

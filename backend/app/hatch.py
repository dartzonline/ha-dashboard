"""Hatch Rest sound machines reflashed with ESPHome: the night light and clock schedule.

The firmware's own schedules work in whole minutes and start a light or a sound, so "show the clock
for ten seconds of every minute" is driven from here. It runs in the add-on, not the browser, so it
keeps going while every tablet is asleep.

* Night (`nightStart` to `nightEnd`): the night light is held on red, and the clock shows for the
  first `blinkSeconds` of each minute.
* Day window (`dayStart` to `dayEnd`): the clock does the same; the night light is left alone.
* Any other time the clock is kept off. With the schedule switched off, the clock is put back on.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, time as clock_time, tzinfo
from typing import Any, Awaitable, Callable

from . import heartbeat

logger = logging.getLogger(__name__)

_NIGHT_LIGHT = re.compile(r"^light\.(\w*hatch\w*)_night_light$")
_LIGHT = re.compile(r"^light\.\w*hatch\w*_(night_light|clock_display)$")
# A gadget's own screen (the Echo Show) and its status lamps (the Hatch) are lights to Home Assistant only.
_PART = re.compile(r"^light\.\w+_(screen|indicator)$")
_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
RED = [255, 0, 0, 0]


@dataclass(frozen=True)
class HatchSettings:
    enabled: bool = True
    night_light: bool = True
    brightness: int = 20
    night_start: clock_time = clock_time(19, 0)
    night_end: clock_time = clock_time(7, 0)
    day_start: clock_time = clock_time(11, 0)
    day_end: clock_time = clock_time(17, 0)
    blink_seconds: int = 10


def _time(value: Any, default: clock_time) -> clock_time:
    match = _CLOCK.match(value) if isinstance(value, str) else None
    return clock_time(int(match.group(1)), int(match.group(2))) if match else default


def _whole(value: Any, default: int, low: int, high: int) -> int:
    return value if type(value) is int and low <= value <= high else default


def settings_from_overrides(overrides: dict[str, Any]) -> HatchSettings:
    raw = overrides.get("hatchSchedule")
    if not isinstance(raw, dict):
        return HatchSettings()
    default = HatchSettings()
    return HatchSettings(
        enabled=raw.get("enabled") if isinstance(raw.get("enabled"), bool) else default.enabled,
        night_light=raw.get("nightLight") if isinstance(raw.get("nightLight"), bool) else default.night_light,
        brightness=_whole(raw.get("brightness"), default.brightness, 1, 100),
        night_start=_time(raw.get("nightStart"), default.night_start),
        night_end=_time(raw.get("nightEnd"), default.night_end),
        day_start=_time(raw.get("dayStart"), default.day_start),
        day_end=_time(raw.get("dayEnd"), default.day_end),
        blink_seconds=_whole(raw.get("blinkSeconds"), default.blink_seconds, 1, 50),
    )


def settings_as_dict(settings: HatchSettings) -> dict[str, Any]:
    return {
        "enabled": settings.enabled,
        "nightLight": settings.night_light,
        "brightness": settings.brightness,
        "nightStart": settings.night_start.strftime("%H:%M"),
        "nightEnd": settings.night_end.strftime("%H:%M"),
        "dayStart": settings.day_start.strftime("%H:%M"),
        "dayEnd": settings.day_end.strftime("%H:%M"),
        "blinkSeconds": settings.blink_seconds,
    }


def is_hatch_light(entity_id: str) -> bool:
    """The Hatch's night light or clock: meant to stay on, so nothing may switch it off as forgotten."""
    return bool(_LIGHT.match(entity_id)) or is_gadget_part(entity_id)


def is_gadget_part(entity_id: str) -> bool:
    """A gadget's screen or status lamp, which is no room's light."""
    return bool(_PART.match(entity_id))


def within(moment: clock_time, start: clock_time, end: clock_time) -> bool:
    """Whether `moment` is in [start, end), where the window may run over midnight."""
    if start <= end:
        return start <= moment < end
    return moment >= start or moment < end


class HatchKeeper:
    def __init__(
        self,
        get_states: Callable[[], Awaitable[list[dict[str, Any]]]],
        call_service: Callable[[str, str, dict[str, Any]], Awaitable[Any]],
        get_zone: Callable[[], Awaitable[tzinfo]],
        get_overrides: Callable[[], dict[str, Any]],
    ) -> None:
        self._get_states = get_states
        self._call_service = call_service
        self._get_zone = get_zone
        self._get_overrides = get_overrides
        self._dark: set[str] = set()  # clocks this keeper switched off and has not switched back on
        self._lit: set[str] = set()  # night lights this keeper is holding on for the night
        self._blinking: list[str] = []

    async def _light(self, service: str, entity_id: str, **data: Any) -> bool:
        try:
            await self._call_service("light", service, {"entity_id": entity_id, **data})
            return True
        except Exception:  # one unplugged Hatch must not stop the others
            logger.warning("Hatch: light.%s failed for %s", service, entity_id, exc_info=True)
            return False

    async def start_of_minute(self, now: datetime) -> None:
        settings = settings_from_overrides(self._get_overrides())
        moment = now.time()
        night = settings.enabled and within(moment, settings.night_start, settings.night_end)
        blink = night or (settings.enabled and within(moment, settings.day_start, settings.day_end))
        states = {str(entity.get("entity_id")): entity for entity in await self._get_states()}
        self._blinking = []
        for entity_id in states:
            match = _NIGHT_LIGHT.match(entity_id)
            if not match:
                continue
            await self._keep_night_light(entity_id, states[entity_id], night and settings.night_light, settings)
            clock = f"light.{match.group(1)}_clock_display"
            entity = states.get(clock)
            if entity is None or entity.get("state") == "unavailable":
                continue
            if blink:
                if await self._light("turn_on", clock):
                    self._dark.discard(clock)
                self._blinking.append(clock)
            elif settings.enabled:
                if entity.get("state") == "on" and await self._light("turn_off", clock):
                    self._dark.add(clock)
            elif clock in self._dark and await self._light("turn_on", clock):
                self._dark.discard(clock)

    async def _keep_night_light(self, entity_id: str, entity: dict[str, Any], wanted: bool, settings: HatchSettings) -> None:
        state = entity.get("state")
        if state == "unavailable":
            return
        colour = (entity.get("attributes") or {}).get("rgbw_color")
        red = state == "on" and list(colour or []) == RED
        if wanted:
            # Already red: leave the brightness, so the buttons on the Hatch still dim it.
            if red or await self._light("turn_on", entity_id, rgbw_color=RED, brightness_pct=settings.brightness):
                self._lit.add(entity_id)
        elif entity_id in self._lit:
            if not red or await self._light("turn_off", entity_id):
                self._lit.discard(entity_id)

    async def end_of_blink(self) -> None:
        for clock in self._blinking:
            if await self._light("turn_off", clock):
                self._dark.add(clock)
        self._blinking = []

    async def run(self) -> None:
        while True:
            try:
                await asyncio.sleep(60 - time.time() % 60)
                minute = math.floor(time.time() / 60 + 0.5) * 60
                await self.start_of_minute(datetime.fromtimestamp(minute, await self._get_zone()))
                heartbeat.beat("hatch")
                if self._blinking:
                    seconds = settings_from_overrides(self._get_overrides()).blink_seconds
                    await asyncio.sleep(max(0.0, minute + seconds - time.time()))
                    await self.end_of_blink()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Hatch schedule tick failed")

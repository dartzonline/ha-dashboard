"""Home modes: Home, Away, Night, Guest and Vacation, one switch that changes how the house behaves.

The mode is the add-on's, kept in `modes.json`, so every tablet shows the same one and rules can
read it. It changes in two ways:

* By hand, from the panel. A hand-picked Home, Away or Night holds until the automatic choice next
  changes (someone arrives, everyone leaves, night starts or ends). Guest and Vacation hold until
  someone changes them by hand.
* Automatically, once a minute: Night between `nightStart` and `nightEnd` while someone is home;
  Away once every chosen household phone has been off the Wi-Fi for `awayAfterMinutes`. With no
  phones chosen there is no automatic Away (Home Assistant's own `person` presence was found stale
  for days in this house, so it is not trusted).

Entering a mode runs that mode's actions, each switched on or off in Settings: lock the doors,
switch lights off, run the Night routine. Vacation also switches a few lights on and off in the
evening so the house looks lived in.
"""

from __future__ import annotations

import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, time as clock_time
from pathlib import Path
from typing import Any, Awaitable, Callable

from . import hatch, house_watch
from .atomic import write_text_atomic

logger = logging.getLogger(__name__)

MODES = ("home", "away", "night", "guest", "vacation")
MANUAL_ONLY = {"guest", "vacation"}
_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
VACATION_LIGHTS_UNTIL = clock_time(23, 0)
# Roughly one change every 25 minutes while the vacation evening runs.
VACATION_CHANGE_CHANCE = 1 / 25

DEFAULT_ACTIONS: dict[str, dict[str, bool]] = {
    "away": {"lockDoors": True, "lightsOff": True},
    "night": {"nightRoutine": False},
    "vacation": {"lockDoors": True, "lightsOff": True, "simulateLights": True},
    "home": {},
    "guest": {},
}


@dataclass(frozen=True)
class ModeSettings:
    auto: bool = True
    night_start: clock_time = clock_time(22, 30)
    night_end: clock_time = clock_time(6, 30)
    phones: tuple[str, ...] = ()
    away_after_s: float = 15 * 60.0
    actions: dict[str, dict[str, bool]] = field(default_factory=lambda: {mode: dict(flags) for mode, flags in DEFAULT_ACTIONS.items()})
    vacation_lights: tuple[str, ...] = ()


def _clock(value: Any, default: clock_time) -> clock_time:
    match = _CLOCK.match(value) if isinstance(value, str) else None
    return clock_time(int(match.group(1)), int(match.group(2))) if match else default


def settings_from_overrides(overrides: dict[str, Any]) -> ModeSettings:
    raw = overrides.get("homeModes")
    default = ModeSettings()
    if not isinstance(raw, dict):
        return default
    actions = {mode: dict(flags) for mode, flags in DEFAULT_ACTIONS.items()}
    for mode, flags in (raw.get("actions") or {}).items():
        if mode in actions and isinstance(flags, dict):
            actions[mode].update({key: value for key, value in flags.items() if key in DEFAULT_ACTIONS[mode] and isinstance(value, bool)})
    minutes = raw.get("awayAfterMinutes")
    return ModeSettings(
        auto=raw.get("auto") if isinstance(raw.get("auto"), bool) else default.auto,
        night_start=_clock(raw.get("nightStart"), default.night_start),
        night_end=_clock(raw.get("nightEnd"), default.night_end),
        phones=tuple(item for item in raw.get("phones") or [] if isinstance(item, str) and item.startswith("device_tracker.")),
        away_after_s=float(minutes) * 60 if type(minutes) is int and 1 <= minutes <= 240 else default.away_after_s,
        actions=actions,
        vacation_lights=tuple(item for item in raw.get("vacationLights") or [] if isinstance(item, str) and item.startswith("light.")),
    )


def settings_as_dict(settings: ModeSettings) -> dict[str, Any]:
    return {
        "auto": settings.auto,
        "nightStart": settings.night_start.strftime("%H:%M"),
        "nightEnd": settings.night_end.strftime("%H:%M"),
        "phones": list(settings.phones),
        "awayAfterMinutes": round(settings.away_after_s / 60),
        "actions": settings.actions,
        "vacationLights": list(settings.vacation_lights),
    }


def lights_to_switch_off(states: list[dict[str, Any]]) -> list[str]:
    """Lights that are on and meant to be switchable: not groups, not landscape or holiday lights, not the Hatch."""
    excluded = house_watch.current_settings().light_excluded_ids
    return [
        str(entity["entity_id"]) for entity in states
        if str(entity.get("entity_id", "")).startswith("light.") and entity.get("state") == "on"
        and not house_watch.is_group(entity) and not house_watch.is_exempt_light(entity)
        and entity["entity_id"] not in excluded and not hatch.is_hatch_light(str(entity["entity_id"]))
    ]


def locks_to_lock(states: list[dict[str, Any]]) -> list[str]:
    return [
        str(entity["entity_id"]) for entity in states
        if str(entity.get("entity_id", "")).startswith("lock.") and entity.get("state") == "unlocked"
        and not house_watch._is_car(entity)
    ]


class ModeKeeper:
    def __init__(
        self,
        store_path: Path,
        call_service: Callable[[str, str, dict[str, Any]], Awaitable[Any]],
        run_night_routine: Callable[[], Awaitable[Any]],
        rng: random.Random | None = None,
    ) -> None:
        self._path = store_path
        self._call_service = call_service
        self._run_night_routine = run_night_routine
        self._rng = rng or random.Random()
        self._last_phone_home: float | None = None
        self._last_desired: str | None = None
        self.last_actions: list[str] = []

    # --- state ------------------------------------------------------------------------

    def state(self) -> dict[str, Any]:
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict) or data.get("mode") not in MODES:
            data = {"mode": "home", "since": time.time(), "manual": False}
        return data

    def _write(self, mode: str, manual: bool, moment: float) -> None:
        write_text_atomic(self._path, json.dumps({"mode": mode, "since": moment, "manual": manual}))

    # --- choosing ---------------------------------------------------------------------

    def desired(self, states: list[dict[str, Any]], local: datetime, moment: float, settings: ModeSettings) -> str:
        """What the automatic rules say the mode should be right now."""
        if settings.phones:
            present = {str(entity.get("entity_id")): entity.get("state") for entity in states}
            if any(present.get(phone) == "home" for phone in settings.phones) or self._last_phone_home is None:
                self._last_phone_home = moment
            if moment - self._last_phone_home >= settings.away_after_s:
                return "away"
        return "night" if hatch.within(local.time(), settings.night_start, settings.night_end) else "home"

    async def set_mode(self, mode: str, states: list[dict[str, Any]], settings: ModeSettings, manual: bool, moment: float | None = None) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown mode: {mode}")
        moment = moment if moment is not None else time.time()
        previous = self.state()["mode"]
        self._write(mode, manual, moment)
        if mode != previous:
            logger.info("Home mode: %s -> %s (%s)", previous, mode, "by hand" if manual else "automatic")
            await self._enter(mode, states, settings)

    async def tick(self, states: list[dict[str, Any]], local: datetime, moment: float, settings: ModeSettings) -> None:
        current = self.state()
        desired = self.desired(states, local, moment, settings)
        changed = desired != self._last_desired
        first_look = self._last_desired is None
        self._last_desired = desired
        if settings.auto and current["mode"] not in MANUAL_ONLY and desired != current["mode"]:
            # A hand-picked mode holds until the automatic choice moves; on the first look after a
            # restart nothing is overridden, so a restart never undoes a choice.
            if not first_look and (changed or not current.get("manual")):
                await self.set_mode(desired, states, settings, manual=False, moment=moment)
        if current["mode"] == "vacation" and settings.actions["vacation"].get("simulateLights"):
            await self._vacation_evening(states, local, settings)

    # --- acting -----------------------------------------------------------------------

    async def _call(self, domain: str, service: str, entity_ids: list[str]) -> None:
        for entity_id in entity_ids:
            try:
                await self._call_service(domain, service, {"entity_id": entity_id})
                self.last_actions.append(f"{domain}.{service} {entity_id}")
            except Exception:
                logger.warning("Home mode: %s.%s failed for %s", domain, service, entity_id, exc_info=True)
        self.last_actions = self.last_actions[-50:]

    async def _enter(self, mode: str, states: list[dict[str, Any]], settings: ModeSettings) -> None:
        actions = settings.actions.get(mode, {})
        if actions.get("lockDoors"):
            await self._call("lock", "lock", locks_to_lock(states))
        if actions.get("lightsOff"):
            await self._call("light", "turn_off", lights_to_switch_off(states))
        if actions.get("nightRoutine"):
            try:
                await self._run_night_routine()
                self.last_actions.append("night routine")
            except Exception:
                logger.warning("Home mode: the Night routine failed", exc_info=True)

    async def _vacation_evening(self, states: list[dict[str, Any]], local: datetime, settings: ModeSettings) -> None:
        present = {str(entity.get("entity_id")): entity for entity in states}
        lights = [light for light in settings.vacation_lights if light in present and present[light].get("state") in ("on", "off")]
        if not lights:
            return
        dark = (present.get("sun.sun") or {}).get("state") == "below_horizon"
        evening = dark and local.time() < VACATION_LIGHTS_UNTIL and local.hour >= 12
        if not evening:
            on = [light for light in lights if present[light].get("state") == "on"]
            if on and local.time() >= VACATION_LIGHTS_UNTIL:
                await self._call("light", "turn_off", on)
            return
        if self._rng.random() < VACATION_CHANGE_CHANCE:
            light = self._rng.choice(lights)
            await self._call("light", "turn_off" if present[light].get("state") == "on" else "turn_on", [light])

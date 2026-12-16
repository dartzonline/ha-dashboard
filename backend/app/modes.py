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

Away also needs a quiet house: no indoor motion for `QUIET_FOR_S`, so one phone dropping off the
Wi-Fi never locks up with someone inside. Modes never touch the thermostat: the dog stays in the den
while everyone is out, so the house is never set back.

A household phone is a tracker id, `mac:<address>` or `name:<text>`. A MAC or name matches whichever
router tracker shows it now (the Orbi's `mac`, `host_name` or friendly name), so a phone keeps
counting after Home Assistant makes a new tracker entity for it. An iPhone shows a stable MAC only
with its Private Wi-Fi Address set to Off or Fixed, and its own name only once renamed from "iPhone".

Pet care: while Away (not Vacation, when the dog is at the sitter's) the den's temperature is watched, and the household's phones
hear about it if it stays outside `petLow`..`petHigh` for `PET_OUT_FOR_S`, or if the sensor stops
reporting.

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
QUIET_FOR_S = 15 * 60.0
PET_OUT_FOR_S = 10 * 60.0
PET_SILENT_FOR_S = 30 * 60.0
PET_REMIND_EVERY_S = 2 * 3600.0
# Anil's iPhone through the Home Assistant app (GPS), and the router's entry for the iPhone that comes
# and goes like a carried phone, believed to be Swetcha's. Changed in the mode sheet's settings.
DEFAULT_PHONES = ("device_tracker.anils_iphone_2", "device_tracker.iphone_19")
DEFAULT_PET_SENSOR = "sensor.office_temperature_temperature_2"
_MOTION_CLASSES = {"motion", "occupancy", "presence"}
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
    phones: tuple[str, ...] = DEFAULT_PHONES
    away_after_s: float = 15 * 60.0
    actions: dict[str, dict[str, bool]] = field(default_factory=lambda: {mode: dict(flags) for mode, flags in DEFAULT_ACTIONS.items()})
    vacation_lights: tuple[str, ...] = ()
    pet_enabled: bool = True
    pet_sensor: str = DEFAULT_PET_SENSOR
    pet_low: float = 62.0
    pet_high: float = 80.0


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
    pet = raw.get("petCare") if isinstance(raw.get("petCare"), dict) else {}
    low, high = pet.get("low"), pet.get("high")
    low = float(low) if isinstance(low, (int, float)) and not isinstance(low, bool) else default.pet_low
    high = float(high) if isinstance(high, (int, float)) and not isinstance(high, bool) else default.pet_high
    if low >= high:
        low, high = default.pet_low, default.pet_high
    phones = raw.get("phones")
    return ModeSettings(
        auto=raw.get("auto") if isinstance(raw.get("auto"), bool) else default.auto,
        night_start=_clock(raw.get("nightStart"), default.night_start),
        night_end=_clock(raw.get("nightEnd"), default.night_end),
        phones=tuple(dict.fromkeys(entry for entry in (normalise_phone(item) for item in phones if isinstance(item, str)) if entry)) if isinstance(phones, list) else default.phones,
        away_after_s=float(minutes) * 60 if type(minutes) is int and 1 <= minutes <= 240 else default.away_after_s,
        actions=actions,
        vacation_lights=tuple(item for item in raw.get("vacationLights") or [] if isinstance(item, str) and item.startswith("light.")),
        pet_enabled=pet.get("enabled") if isinstance(pet.get("enabled"), bool) else default.pet_enabled,
        pet_sensor=pet.get("sensor") if isinstance(pet.get("sensor"), str) and pet["sensor"].startswith("sensor.") else default.pet_sensor,
        pet_low=low,
        pet_high=high,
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
        "petCare": {"enabled": settings.pet_enabled, "sensor": settings.pet_sensor, "low": settings.pet_low, "high": settings.pet_high},
    }


_MAC = re.compile(r"^mac:([0-9a-f]{2}(?::[0-9a-f]{2}){5})$")
_PHONE = re.compile(r"^(device_tracker\.[a-z0-9_]+|mac:[0-9a-f]{2}(?::[0-9a-f]{2}){5}|name:.{2,40})$")


def normalise_phone(entry: str) -> str | None:
    entry = entry.strip()
    lowered = entry.lower()
    if lowered.startswith(("mac:", "device_tracker.")):
        entry = lowered.replace("-", ":")
    elif lowered.startswith("name:"):
        entry = "name:" + entry[5:].strip()
    return entry if _PHONE.match(entry) else None


def phone_is_home(entry: str, states: list[dict[str, Any]]) -> bool:
    """Whether the phone this entry names is on the Wi-Fi (or, for a GPS tracker, at home)."""
    mac = _MAC.match(entry)
    wanted = entry[5:].strip().lower() if entry.startswith("name:") else None
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        if not entity_id.startswith("device_tracker.") or entity.get("state") != "home":
            continue
        attributes = entity.get("attributes") or {}
        if entity_id == entry:
            return True
        if mac and str(attributes.get("mac") or "").lower().replace("-", ":") == mac.group(1):
            return True
        if wanted and any(wanted in str(attributes.get(key) or "").lower() for key in ("host_name", "friendly_name")):
            return True
    return False


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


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
        notify: Callable[[str, str], Awaitable[Any]] | None = None,
    ) -> None:
        self._notify = notify
        self._last_motion: float | None = None
        self._pet_out_since: float | None = None
        self._pet_silent_since: float | None = None
        self._pet_alerted_at: float | None = None
        self.pet: dict[str, Any] | None = None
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
        return {**data, "pet": self.pet}

    def _write(self, mode: str, manual: bool, moment: float) -> None:
        write_text_atomic(self._path, json.dumps({"mode": mode, "since": moment, "manual": manual}))

    # --- choosing ---------------------------------------------------------------------

    def desired(self, states: list[dict[str, Any]], local: datetime, moment: float, settings: ModeSettings) -> str:
        """What the automatic rules say the mode should be right now."""
        if any(self._motion_now(entity, moment) for entity in states) or self._last_motion is None:
            self._last_motion = moment
        if settings.phones:
            if any(phone_is_home(phone, states) for phone in settings.phones) or self._last_phone_home is None:
                self._last_phone_home = moment
            quiet = moment - self._last_motion >= QUIET_FOR_S
            if moment - self._last_phone_home >= settings.away_after_s and quiet:
                return "away"
        return "night" if hatch.within(local.time(), settings.night_start, settings.night_end) else "home"

    @staticmethod
    def _motion_now(entity: dict[str, Any], moment: float) -> bool:
        """Motion now, or within the quiet window by the sensor's own clock."""
        if not str(entity.get("entity_id", "")).startswith("binary_sensor."):
            return False
        if (entity.get("attributes") or {}).get("device_class") not in _MOTION_CLASSES:
            return False
        if entity.get("state") == "on":
            return True
        try:
            changed = datetime.fromisoformat(str(entity.get("last_changed")).replace("Z", "+00:00")).timestamp()
        except ValueError:
            return False
        return entity.get("state") == "off" and moment - changed < QUIET_FOR_S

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
        mode_now = self.state()["mode"]
        if mode_now == "vacation" and settings.actions["vacation"].get("simulateLights"):
            await self._vacation_evening(states, local, settings)
        # Away only: on Vacation the dog is at the sitter's.
        await self._pet_watch(states, moment, settings, mode_now == "away")

    async def _pet_watch(self, states: list[dict[str, Any]], moment: float, settings: ModeSettings, out: bool) -> None:
        sensor = next((entity for entity in states if entity.get("entity_id") == settings.pet_sensor), None)
        temperature = _number(sensor.get("state")) if sensor else None
        unit = str(((sensor or {}).get("attributes") or {}).get("unit_of_measurement") or "")
        status = "unknown" if temperature is None else "cold" if temperature < settings.pet_low else "hot" if temperature > settings.pet_high else "ok"
        self.pet = {"enabled": settings.pet_enabled, "watching": settings.pet_enabled and out, "temperature": temperature, "unit": unit, "status": status} if settings.pet_enabled else None
        if not (settings.pet_enabled and out):
            self._pet_out_since = self._pet_silent_since = self._pet_alerted_at = None
            return
        self._pet_out_since = (self._pet_out_since or moment) if status in ("cold", "hot") else None
        self._pet_silent_since = (self._pet_silent_since or moment) if status == "unknown" else None
        message = None
        if self._pet_out_since is not None and moment - self._pet_out_since >= PET_OUT_FOR_S:
            message = f"The den is {temperature:.0f}{unit} with the dog in it ({'below' if status == 'cold' else 'above'} {settings.pet_low if status == 'cold' else settings.pet_high:.0f}{unit})."
        elif self._pet_silent_since is not None and moment - self._pet_silent_since >= PET_SILENT_FOR_S:
            message = "The den's temperature sensor has stopped reporting while the dog is home alone."
        if message is None:
            self._pet_alerted_at = None
            return
        if self._pet_alerted_at is not None and moment - self._pet_alerted_at < PET_REMIND_EVERY_S:
            return
        self._pet_alerted_at = moment
        if self._notify:
            try:
                await self._notify("Check on the dog", message)
            except Exception:
                logger.warning("Could not send the pet-care alert", exc_info=True)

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

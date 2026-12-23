"""House watch: things left running or left open, and how long for.

Home Assistant shows that a light is on or a door is open, but not how long it
has been that way. Most of what goes wrong in a house shows up as time: a light
burning all day in an empty room, the garage left open overnight, a sprinkler
zone stuck on. Each rule here reads `last_changed` and decides when the state
turns into a finding.

Every rule warns. Only rules where switching something *off* is always safe
take action, and only after a much longer delay than the warning:

| Rule            | Warns  | Escalates | Action                    |
| --------------- | ------ | --------- | ------------------------- |
| Light left on   | 2h     | --        | switched off at 4h (*)    |
| Irrigation      | 1h     | --        | shut off at 2h            |
| Fridge door     | --     | 5m        | --                        |
| Garage open     | 30m    | 2h        | --                        |
| Lock unlocked   | 30m    | --        | --                        |
| Open while HVAC | 10m    | --        | --                        |
| Away, light on  | 30m    | --        | --                        |
| Away, media on  | 30m    | --        | --                        |
| Space heater    | 3h     | 6h        | --                        |
| Away, heater on | --     | 30m       | --                        |
| Frost watering  | --     | at once   | shut off at once          |
| Open after dark | 30m    | --        | --                        |
| Garage at night | --     | 15m       | --                        |
| Unlocked, night | --     | 30m       | --                        |
| Window in rain  | 5m     | --        | --                        |
| Open, all away  | 15m    | --        | --                        |
| Outdoor light, daytime | 1h | --     | --                        |
| Oven / stove    | 1h     | 3h        | --                        |
| Fridge too warm | > 8°C  | freezer > -8°C | --                   |
| Heating empty house | 2h | --        | --                        |
| Laundry waiting | 20m    | --        | --                        |
| Bath fan        | 1h     | --        | --                        |
| Pantry door     | 10m    | --        | light off 10m after it came on with the door open |
| Car, garage open | --    | after dark | --                       |
| Garage light    | 15m    | --        | switched off at 1h        |
| Car not plugged in | after dark, <= 30% | -- | --                |

"Everyone is away" needs more than the phones saying so: any motion in the last hour means
someone is home. Phone location that only updates while the app is open left the house looking
empty while people moved around in it.

The garage light is timed from whichever came later, the light coming on or the garage door
closing: a light left burning in a shut garage is almost always forgotten, so it gets a much
shorter limit than other lights (15 minutes to warn, off at an hour), and only while the door is
closed. With no garage door in Home Assistant the rule stays quiet.

A plug-in hybrid parked for the night under 30% charge and not plugged in gets an info finding
after dark. Without a location the car might be parked away from home; the wording only says what
is true ("not plugged in"), and the morning finds it gone once the car is charging.

A car's lock is not a house door. An unlocked car in a closed garage is fine; an unlocked car
with the garage open after dark is the problem, and that is what the car rule reports.

"After dark" and "daytime" come from `sun.sun`; "raining" from the weather entity. Without
them those rules stay quiet. Outdoor lights in daylight and bath fans are offered by the
Health page's one-tap switch-off, never switched off on their own.

Frost watering is irrigation running while it is 2°C or colder outside: the water
freezes on paths and in the pipes, so it is shut off on the next check rather than
after the usual hour. The temperature comes from an outdoor sensor, or failing that
the weather entity; with neither, the rule stays quiet.

Space heaters are only warned about. Switching one off is safe, but it may be
keeping a room warm on purpose; the Health page offers a one-tap switch-off instead.

Garages and locks are never acted on. Closing a garage door that nobody can
see, or throwing a deadbolt on a door that may be ajar, is the kind of thing
a person should decide.

(*) The light switch-off time is a setting, as is the list of lights left out of it
(the nursery clock by default). The warning comes at 2h, or halfway to the switch-off
when that is sooner.

Lights meant to stay on are exempt. Landscape lighting runs all night, so any
light whose entity id or name contains one of `EXEMPT_LIGHT_TERMS`, and any light
on the household's excluded list, is ignored by every rule. Light *groups* (Home Assistant light groups and Hue rooms) are
skipped too. Their members are judged one by one, and switching off a group
could switch off an exempt light inside it.

Errors all go in the safe direction. A Home Assistant restart rewrites
`last_changed` on every entity, which can only make a state look *younger*,
so the worst case is a late warning or a late switch-off, never an early one.
A missing timestamp means the entity is left alone.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable

from . import hatch
from . import heartbeat
from . import laundry

logger = logging.getLogger(__name__)

MINUTE = 60.0
HOUR = 3600.0

LIGHT_WARN_AFTER_S = 2 * HOUR
LIGHT_AUTO_OFF_AFTER_S = 4 * HOUR
DEFAULT_LIGHT_EXCLUDED_IDS: tuple[str, ...] = ("light.my_rest_clock",)
IRRIGATION_WARN_AFTER_S = 1 * HOUR
IRRIGATION_AUTO_OFF_AFTER_S = 2 * HOUR
FRIDGE_CRITICAL_AFTER_S = 5 * MINUTE
GARAGE_WARN_AFTER_S = 30 * MINUTE
GARAGE_CRITICAL_AFTER_S = 2 * HOUR
LOCK_WARN_AFTER_S = 30 * MINUTE
HVAC_OPEN_WARN_AFTER_S = 10 * MINUTE
AWAY_WARN_AFTER_S = 30 * MINUTE
HEATER_WARN_AFTER_S = 3 * HOUR
HEATER_CRITICAL_AFTER_S = 6 * HOUR
FROST_LIMIT_C = 2.0

# Matched case-insensitively against the entity id *and* the friendly name.
# Christmas lights are meant to run all evening, so they are never switched off for being left on.
EXEMPT_LIGHT_TERMS: tuple[str, ...] = ("landscape", "christmas", "xmas")
HEATER_TERMS: tuple[str, ...] = ("heater",)
# A water heater is meant to stay on.
NOT_HEATER_TERMS: tuple[str, ...] = ("water",)
OUTDOOR_TERMS: tuple[str, ...] = ("outdoor", "outside", "open_weather")
OUTDOOR_LIGHT_TERMS: tuple[str, ...] = (
    "porch", "patio", "outdoor", "outside", "driveway", "garden", "landscape", "deck", "yard", "flood", "exterior",
)
OVEN_TERMS: tuple[str, ...] = ("oven", "stove", "cooktop", "hob")
OVEN_ON_STATES = {"on", "heating", "preheating", "preheat", "cooking", "bake", "baking", "broil", "roasting"}
LAUNDRY_TERMS: tuple[str, ...] = ("washer", "dryer", "dishwasher", "washing_machine", "washing machine")
LAUNDRY_DONE_STATES = {"complete", "completed", "finished", "finish", "end", "done", "cycle_finished"}
BATH_FAN_TERMS: tuple[str, ...] = ("bath", "exhaust")
RAIN_CONDITIONS = {"rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail"}

NIGHT_OPEN_WARN_AFTER_S = 30 * MINUTE
MOTION_MEANS_HOME_S = 1 * HOUR
PANTRY_DOOR_LIGHT_OFF_AFTER_S = 10 * MINUTE
CAR_TERMS: tuple[str, ...] = ("volvo", "car", "xc60", "tesla", "vehicle")
# Rooms whose light follows a door: the light is on because the door is open.
DOOR_LIT_ROOMS: tuple[str, ...] = ("pantry", "closet")
MOTION_CLASSES = {"motion", "occupancy", "presence"}
NIGHT_GARAGE_CRITICAL_AFTER_S = 15 * MINUTE
NIGHT_LOCK_CRITICAL_AFTER_S = 30 * MINUTE
RAIN_WINDOW_WARN_AFTER_S = 5 * MINUTE
AWAY_OPEN_WARN_AFTER_S = 15 * MINUTE
DAYLIGHT_LIGHT_WARN_AFTER_S = 1 * HOUR
OVEN_WARN_AFTER_S = 1 * HOUR
OVEN_CRITICAL_AFTER_S = 3 * HOUR
FRIDGE_WARM_C = 8.0
FREEZER_WARM_C = -8.0
EMPTY_HOUSE_HVAC_AFTER_S = 2 * HOUR
LAUNDRY_WAITING_AFTER_S = 20 * MINUTE
LAUNDRY_FORGET_AFTER_S = 12 * HOUR
BATH_FAN_WARN_AFTER_S = 1 * HOUR
GARAGE_LIGHT_WARN_AFTER_S = 15 * MINUTE
GARAGE_LIGHT_OFF_AFTER_S = 1 * HOUR
CAR_PLUG_BELOW_PCT = 30.0
CAR_PARKED_AFTER_S = 30 * MINUTE
CAR_DARK_AFTER_S = 30 * MINUTE
# Two weeks and a day, so the weekly report can compare this week with the one before.
JOURNAL_KEEP_S = 15 * 24 * HOUR
JOURNAL_MAX = 3000
IRRIGATION_TERMS: tuple[str, ...] = ("irrigation", "sprinkler", "drip")
FRIDGE_TERMS: tuple[str, ...] = ("fridge", "freezer", "refrigerator")
GARAGE_TERMS: tuple[str, ...] = ("garage", "garrage")

OPENING_CLASSES = {"door", "window", "opening"}
DEAD_STATES = {"unavailable", "unknown"}

# How often the backend checks. A minute is precise enough for the shortest
# limit here and costs one /api/states call per minute.
CHECK_INTERVAL_S = 60.0

# After a failed action, wait this long before trying the same entity again, so
# an unreachable bulb does not get a service call every minute all night.
RETRY_AFTER_S = 15 * MINUTE

SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2}


# --- household settings ---------------------------------------------------


@dataclass(frozen=True)
class WatchSettings:
    """What the household can change from the Settings page."""

    light_auto_off_s: float = LIGHT_AUTO_OFF_AFTER_S
    # Lights that are warned about and switched off like any other, except these.
    light_excluded_ids: frozenset[str] = frozenset(DEFAULT_LIGHT_EXCLUDED_IDS)

    @property
    def light_warn_s(self) -> float:
        """Warn at the usual 2h, or halfway to the switch-off when that comes sooner."""
        return min(LIGHT_WARN_AFTER_S, self.light_auto_off_s / 2)


def settings_from_overrides(overrides: dict[str, Any]) -> WatchSettings:
    """Reads the stored overrides; a missing or malformed value falls back to its default."""
    minutes = overrides.get("lightAutoOffMinutes")
    excluded = overrides.get("lightAutoOffExcludedIds")
    return WatchSettings(
        light_auto_off_s=(
            minutes * MINUTE
            if isinstance(minutes, (int, float)) and not isinstance(minutes, bool) and minutes >= 1
            else LIGHT_AUTO_OFF_AFTER_S
        ),
        light_excluded_ids=(
            frozenset(item for item in excluded if isinstance(item, str))
            if isinstance(excluded, list)
            else frozenset(DEFAULT_LIGHT_EXCLUDED_IDS)
        ),
    )


_settings = WatchSettings()


def apply_settings(settings: WatchSettings) -> None:
    """Makes `settings` the ones every rule and the background loop use from now on."""
    global _settings
    _settings = settings


def current_settings() -> WatchSettings:
    return _settings


# --- entity helpers -------------------------------------------------------


def _parse_time(value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def tidy_name(name: str) -> str:
    """"Media Door Door" -> "Media Door", "pantry door Door" -> "Pantry door": Home Assistant joins
    the device and entity names, which repeats a word whenever the device is named after its job."""
    words = name.split()
    kept = [word for index, word in enumerate(words) if index == 0 or word.lower() != words[index - 1].lower()]
    joined = " ".join(kept)
    return joined[:1].upper() + joined[1:]


def _name(entity: dict[str, Any]) -> str:
    attributes = entity.get("attributes") or {}
    friendly = attributes.get("friendly_name")
    return tidy_name(str(friendly)) if friendly else str(entity.get("entity_id") or "")


def _domain(entity: dict[str, Any]) -> str:
    return str(entity.get("entity_id", "")).split(".", 1)[0]


def _device_class(entity: dict[str, Any]) -> str:
    return str((entity.get("attributes") or {}).get("device_class") or "")


def _mentions(entity: dict[str, Any], terms: Iterable[str]) -> bool:
    searchable = f"{entity.get('entity_id', '')} {_name(entity)}".lower()
    return any(term in searchable for term in terms)


# Lights another schedule keeps on (the Holiday lights group), set each minute by that schedule.
_scheduled_ids: frozenset[str] = frozenset()


def set_scheduled_ids(entity_ids: Iterable[str]) -> None:
    global _scheduled_ids
    _scheduled_ids = frozenset(entity_ids)


def is_exempt_light(entity: dict[str, Any]) -> bool:
    """True for lights meant to stay on: landscape and holiday lighting, the Hatch, scheduled lights."""
    entity_id = str(entity.get("entity_id", ""))
    return _mentions(entity, EXEMPT_LIGHT_TERMS) or hatch.is_hatch_light(entity_id) or entity_id in _scheduled_ids


def is_group(entity: dict[str, Any]) -> bool:
    """A light that stands for other lights: a light group or a Hue room/zone."""
    attributes = entity.get("attributes") or {}
    return isinstance(attributes.get("entity_id"), list) or bool(attributes.get("is_hue_group"))


def _watched_light(entity: dict[str, Any], ctx: "Context") -> bool:
    return (
        _domain(entity) == "light"
        and entity.get("state") == "on"
        and entity.get("entity_id") not in ctx.settings.light_excluded_ids
        and not is_exempt_light(entity)
        and not is_group(entity)
    )


def duration_label(seconds: float) -> str:
    """'2h 05m', or '45m' under an hour."""
    hours, minutes = divmod(int(seconds) // 60, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"


def _limit_label(seconds: float) -> str:
    """'4h', '1h 30m' or '45m' for a limit, without a padded zero."""
    hours, minutes = divmod(int(seconds) // 60, 60)
    if hours and minutes:
        return f"{hours}h {minutes}m"
    return f"{hours}h" if hours else f"{minutes}m"


# --- house-wide context ---------------------------------------------------


@dataclass(frozen=True)
class Context:
    now: float
    # When the last person left, if everyone tracked is away; else None.
    away_since: float | None
    # "heating" or "cooling" if any thermostat is actively running, else None.
    hvac_action: str | None
    settings: WatchSettings
    # Outdoor temperature in °C, when the house reports one.
    outdoor_temp_c: float | None = None
    # When the sun last set (if it is down now) or rose (if it is up), from `sun.sun`.
    dark_since: float | None = None
    light_since: float | None = None
    raining: bool = False
    garage_open: bool = False
    # Room word -> when its door opened, for doors that are open now ("pantry" -> timestamp).
    open_doors: dict[str, float] = field(default_factory=dict)
    # When the garage door last closed, if there is one and every garage door is closed now.
    garage_closed_since: float | None = None
    # The car's charging cable: True plugged in, False not, None when the car does not say.
    car_plugged: bool | None = None
    car_in_use: bool = False


def build_context(states: list[dict[str, Any]], now: float, settings: WatchSettings | None = None) -> Context:
    people = [entity for entity in states if _domain(entity) == "person"]
    away_since: float | None = None
    # Everyone must be known *and* away. A person in `unknown` might be home,
    # and "nobody is tracked" is not the same as "nobody is home".
    if people and all(entity.get("state") not in DEAD_STATES | {"home"} for entity in people):
        stamps = [_parse_time(entity.get("last_changed")) for entity in people]
        if all(stamp is not None for stamp in stamps):
            away_since = max(stamp for stamp in stamps if stamp is not None)
    last_motion = latest_motion(states, now)
    if away_since is not None and last_motion is not None and now - last_motion < MOTION_MEANS_HOME_S:
        away_since = None

    hvac_action: str | None = None
    for entity in states:
        if _domain(entity) != "climate":
            continue
        action = str((entity.get("attributes") or {}).get("hvac_action") or "")
        if action in ("heating", "cooling"):
            hvac_action = action
            break
    dark_since: float | None = None
    light_since: float | None = None
    sun = next((entity for entity in states if entity.get("entity_id") == "sun.sun"), None)
    if sun is not None:
        changed = _parse_time(sun.get("last_changed"))
        if changed is not None:
            if sun.get("state") == "below_horizon":
                dark_since = changed
            elif sun.get("state") == "above_horizon":
                light_since = changed
    raining = any(_domain(entity) == "weather" and entity.get("state") in RAIN_CONDITIONS for entity in states)
    garage_open = any(_is_garage(entity) for entity in states)
    open_doors: dict[str, float] = {}
    for entity in states:
        if _domain(entity) != "binary_sensor" or entity.get("state") != "on" or _device_class(entity) not in OPENING_CLASSES:
            continue
        opened = _parse_time(entity.get("last_changed"))
        for room in DOOR_LIT_ROOMS:
            if opened is not None and _mentions(entity, (room,)):
                open_doors[room] = opened
    garage_closed_since: float | None = None
    if not garage_open:
        closed = [
            _parse_time(entity.get("last_changed")) for entity in states
            if _domain(entity) == "cover" and entity.get("state") == "closed"
            and (_device_class(entity) == "garage" or _mentions(entity, GARAGE_TERMS))
        ]
        stamps = [stamp for stamp in closed if stamp is not None]
        garage_closed_since = max(stamps) if stamps else None
    car_plugged, car_in_use = car_charging_state(states)
    return Context(
        now=now, away_since=away_since, hvac_action=hvac_action, settings=settings or _settings,
        outdoor_temp_c=outdoor_temperature_c(states),
        dark_since=dark_since, light_since=light_since, raining=raining,
        garage_open=garage_open, open_doors=open_doors,
        garage_closed_since=garage_closed_since, car_plugged=car_plugged, car_in_use=car_in_use,
    )


def car_charging_state(states: list[dict[str, Any]]) -> tuple[bool | None, bool]:
    """(plugged in?, being driven?) from the car's charging-connection and connection sensors."""
    plugged: bool | None = None
    in_use = False
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        if _domain(entity) != "sensor" or not _is_car(entity):
            continue
        state = str(entity.get("state", "")).lower()
        if entity_id.endswith("charging_connection_status") and state not in DEAD_STATES:
            plugged = state in ("connected", "plugged_in", "connection_ok") or (
                "connect" in state and "disconnect" not in state
            )
        elif entity_id.endswith("car_connection") and state == "car_in_use":
            in_use = True
    return plugged, in_use


def latest_motion(states: list[dict[str, Any]], now: float) -> float | None:
    """The last moment any motion or occupancy sensor saw someone: now if one is on, else when it cleared."""
    latest: float | None = None
    for entity in states:
        if _domain(entity) != "binary_sensor" or _device_class(entity) not in MOTION_CLASSES:
            continue
        changed = _parse_time(entity.get("last_changed"))
        if changed is None or entity.get("state") not in ("on", "off"):
            continue
        seen = now if entity.get("state") == "on" else changed
        if latest is None or seen > latest:
            latest = seen
    return latest


def _celsius(value: Any, unit: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return (number - 32) * 5 / 9 if unit in ("°F", "F") else number


def outdoor_temperature_c(states: list[dict[str, Any]]) -> float | None:
    """An outdoor temperature sensor if there is one, otherwise the weather entity's reading."""
    for entity in states:
        if (
            _domain(entity) == "sensor"
            and _device_class(entity) == "temperature"
            and entity.get("state") not in DEAD_STATES
            and _mentions(entity, OUTDOOR_TERMS)
        ):
            reading = _celsius(entity.get("state"), (entity.get("attributes") or {}).get("unit_of_measurement"))
            if reading is not None:
                return reading
    weather = [entity for entity in states if _domain(entity) == "weather"]
    weather.sort(key=lambda entity: entity.get("entity_id") != "weather.forecast_home")
    for entity in weather:
        attributes = entity.get("attributes") or {}
        reading = _celsius(attributes.get("temperature"), attributes.get("temperature_unit"))
        if reading is not None:
            return reading
    return None


# --- rules ----------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    rule: str
    category: str
    severity: str
    entity_id: str
    name: str
    seconds: float
    detail: str
    # Set when the rule will act, with the moment it does.
    action: tuple[str, str] | None = None
    action_at: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "category": self.category,
            "severity": self.severity,
            "entityId": self.entity_id,
            "name": self.name,
            "seconds": round(self.seconds),
            "detail": self.detail,
            "actionAt": _iso(self.action_at) if self.action_at is not None else None,
        }


Rule = Callable[[dict[str, Any], float, Context], "Finding | None"]


def _light_left_on(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if not _watched_light(entity, ctx):
        return None
    on_for = ctx.now - since
    limit = ctx.settings.light_auto_off_s
    if on_for < ctx.settings.light_warn_s:
        return None
    overdue = on_for >= limit
    return Finding(
        rule="light_left_on", category="light", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=on_for,
        detail=f"On for {duration_label(on_for)} — " + ("switching off now" if overdue else f"switches off at {_limit_label(limit)}"),
        action=("light", "turn_off"), action_at=since + limit,
    )


def _irrigation_shutoff(entity: dict[str, Any]) -> tuple[str, str] | None:
    """The service that stops this irrigation zone, if it is one and it is running."""
    domain = _domain(entity)
    running = (domain == "valve" and entity.get("state") == "open") or (domain == "switch" and entity.get("state") == "on")
    if not running or not _mentions(entity, IRRIGATION_TERMS):
        return None
    return ("valve", "close_valve") if domain == "valve" else ("switch", "turn_off")


def _irrigation_in_frost(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if ctx.outdoor_temp_c is None or ctx.outdoor_temp_c > FROST_LIMIT_C:
        return None
    action = _irrigation_shutoff(entity)
    if action is None:
        return None
    return Finding(
        rule="irrigation_frost", category="water", severity="critical",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail=f"Running at {ctx.outdoor_temp_c:.0f}°C outside — shutting off before it freezes",
        action=action, action_at=since,
    )


def _space_heater_on(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if _domain(entity) != "switch" or entity.get("state") != "on":
        return None
    if not _mentions(entity, HEATER_TERMS) or _mentions(entity, NOT_HEATER_TERMS):
        return None
    on_for = ctx.now - since
    if ctx.away_since is not None and ctx.now - max(since, ctx.away_since) >= AWAY_WARN_AFTER_S:
        return Finding(
            rule="space_heater_on", category="heater", severity="critical",
            entity_id=str(entity["entity_id"]), name=_name(entity), seconds=on_for,
            detail=f"On while everyone is away ({duration_label(ctx.now - max(since, ctx.away_since))})",
        )
    if on_for < HEATER_WARN_AFTER_S:
        return None
    return Finding(
        rule="space_heater_on", category="heater",
        severity="critical" if on_for >= HEATER_CRITICAL_AFTER_S else "warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=on_for,
        detail=f"On for {duration_label(on_for)}",
    )


def _irrigation_running(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    action = _irrigation_shutoff(entity)
    if action is None:
        return None
    on_for = ctx.now - since
    if on_for < IRRIGATION_WARN_AFTER_S:
        return None
    overdue = on_for >= IRRIGATION_AUTO_OFF_AFTER_S
    return Finding(
        rule="irrigation_running", category="water", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=on_for,
        detail=f"Running for {duration_label(on_for)} — " + ("shutting off now" if overdue else "shuts off at 2h"),
        action=action, action_at=since + IRRIGATION_AUTO_OFF_AFTER_S,
    )


def _fridge_door_open(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if _domain(entity) != "binary_sensor" or entity.get("state") != "on":
        return None
    if _device_class(entity) not in OPENING_CLASSES or not _mentions(entity, FRIDGE_TERMS):
        return None
    open_for = ctx.now - since
    if open_for < FRIDGE_CRITICAL_AFTER_S:
        return None
    return Finding(
        rule="fridge_door_open", category="fridge", severity="critical",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=open_for,
        detail=f"Door open for {duration_label(open_for)}",
    )


def _is_garage(entity: dict[str, Any]) -> bool:
    domain = _domain(entity)
    if domain == "cover":
        return entity.get("state") in ("open", "opening") and (
            _device_class(entity) == "garage" or _mentions(entity, GARAGE_TERMS)
        )
    if domain == "binary_sensor":
        return entity.get("state") == "on" and _device_class(entity) == "garage_door"
    return False


def _garage_open(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if not _is_garage(entity):
        return None
    open_for = ctx.now - since
    if ctx.dark_since is not None and ctx.now - max(since, ctx.dark_since) >= NIGHT_GARAGE_CRITICAL_AFTER_S:
        return Finding(
            rule="garage_open", category="garage", severity="critical",
            entity_id=str(entity["entity_id"]), name=_name(entity), seconds=open_for,
            detail=f"Open after dark ({duration_label(open_for)})",
        )
    if ctx.away_since is not None and ctx.now - max(since, ctx.away_since) >= AWAY_OPEN_WARN_AFTER_S:
        return Finding(
            rule="garage_open", category="garage", severity="critical",
            entity_id=str(entity["entity_id"]), name=_name(entity), seconds=open_for,
            detail=f"Open while everyone is away ({duration_label(open_for)})",
        )
    if open_for < GARAGE_WARN_AFTER_S:
        return None
    return Finding(
        rule="garage_open", category="garage",
        severity="critical" if open_for >= GARAGE_CRITICAL_AFTER_S else "warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=open_for,
        detail=f"Open for {duration_label(open_for)}",
    )


def _is_car(entity: dict[str, Any]) -> bool:
    return _mentions(entity, CAR_TERMS)


def _lock_unlocked(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if _domain(entity) != "lock" or entity.get("state") != "unlocked" or _is_car(entity):
        return None
    unlocked_for = ctx.now - since
    if ctx.dark_since is not None and ctx.now - max(since, ctx.dark_since) >= NIGHT_LOCK_CRITICAL_AFTER_S:
        return Finding(
            rule="lock_unlocked", category="lock", severity="critical",
            entity_id=str(entity["entity_id"]), name=_name(entity), seconds=unlocked_for,
            detail=f"Unlocked after dark ({duration_label(unlocked_for)})",
        )
    if unlocked_for < LOCK_WARN_AFTER_S:
        return None
    return Finding(
        rule="lock_unlocked", category="lock", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=unlocked_for,
        detail=f"Unlocked for {duration_label(unlocked_for)}",
    )


def _open_while_hvac(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if ctx.hvac_action is None:
        return None
    if _domain(entity) != "binary_sensor" or entity.get("state") != "on":
        return None
    if _device_class(entity) not in OPENING_CLASSES or _mentions(entity, FRIDGE_TERMS + GARAGE_TERMS):
        return None
    open_for = ctx.now - since
    if open_for < HVAC_OPEN_WARN_AFTER_S:
        return None
    return Finding(
        rule="open_while_hvac", category="energy", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=open_for,
        detail=f"Open for {duration_label(open_for)} while the HVAC is {ctx.hvac_action}",
    )


def _away_and_on(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if ctx.away_since is None:
        return None
    domain = _domain(entity)
    if domain == "light":
        if not _watched_light(entity, ctx):
            return None
        verb = "On"
    elif domain == "media_player":
        if entity.get("state") not in ("playing", "on"):
            return None
        verb = "Playing" if entity.get("state") == "playing" else "On"
    else:
        return None
    # Counts from whichever happened later: the device coming on, or the last
    # person leaving.
    wasted = ctx.now - max(since, ctx.away_since)
    if wasted < AWAY_WARN_AFTER_S:
        return None
    return Finding(
        rule="away_and_on", category="away", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=wasted,
        detail=f"{verb} while everyone is away ({duration_label(wasted)})",
    )


def _car_unlocked_garage_open(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if _domain(entity) != "lock" or entity.get("state") != "unlocked" or not _is_car(entity):
        return None
    if ctx.dark_since is None or not ctx.garage_open:
        return None
    return Finding(
        rule="car_unlocked_garage_open", category="car", severity="critical",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail="Car unlocked with the garage open after dark",
    )


def _door_lit_room(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    """A pantry (or closet) light left on because its door was left open."""
    if _domain(entity) != "light" or entity.get("state") != "on" or is_group(entity):
        return None
    room = next((term for term in DOOR_LIT_ROOMS if _mentions(entity, (term,))), None)
    if room is None:
        return None
    door_open_since = ctx.open_doors.get(room)
    if door_open_since is None:
        return None
    # Timed from whichever came later, the door opening or the light coming on. Timed from the door
    # alone, a door left open (or a sensor stuck reading open) for hours switched the light off
    # seconds after anyone turned it on.
    started = max(door_open_since, since)
    open_for = ctx.now - started
    if open_for < PANTRY_DOOR_LIGHT_OFF_AFTER_S:
        return None
    return Finding(
        rule="door_lit_room", category="light", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail=f"On with the {room} door open for {duration_label(open_for)} — switching the light off",
        action=("light", "turn_off"), action_at=started + PANTRY_DOOR_LIGHT_OFF_AFTER_S,
    )


def _is_opening(entity: dict[str, Any]) -> bool:
    """A door or window sensor reading open, other than the fridge and the garage."""
    return (
        _domain(entity) == "binary_sensor"
        and entity.get("state") == "on"
        and _device_class(entity) in OPENING_CLASSES
        and not _mentions(entity, FRIDGE_TERMS + GARAGE_TERMS)
    )


def _open_after_dark(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if ctx.dark_since is None or not _is_opening(entity):
        return None
    dark_for = ctx.now - max(since, ctx.dark_since)
    if dark_for < NIGHT_OPEN_WARN_AFTER_S:
        return None
    return Finding(
        rule="open_after_dark", category="night", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail=f"Open after dark ({duration_label(ctx.now - since)})",
    )


def _window_open_in_rain(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if not ctx.raining or not _is_opening(entity) or _device_class(entity) != "window":
        return None
    open_for = ctx.now - since
    if open_for < RAIN_WINDOW_WARN_AFTER_S:
        return None
    return Finding(
        rule="window_in_rain", category="rain", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=open_for,
        detail="Open while it is raining",
    )


def _open_while_away(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if ctx.away_since is None or not _is_opening(entity):
        return None
    away_for = ctx.now - max(since, ctx.away_since)
    if away_for < AWAY_OPEN_WARN_AFTER_S:
        return None
    return Finding(
        rule="open_while_away", category="away", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail=f"Open while everyone is away ({duration_label(away_for)})",
    )


def _outdoor_light_in_daylight(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if ctx.light_since is None or _domain(entity) != "light" or entity.get("state") != "on":
        return None
    if not _mentions(entity, OUTDOOR_LIGHT_TERMS) or is_group(entity):
        return None
    if entity.get("entity_id") in ctx.settings.light_excluded_ids:
        return None
    lit_for = ctx.now - max(since, ctx.light_since)
    if lit_for < DAYLIGHT_LIGHT_WARN_AFTER_S:
        return None
    return Finding(
        rule="outdoor_light_day", category="light", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail=f"On in daylight ({duration_label(lit_for)})",
    )


def _oven_on(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if _domain(entity) in ("light", "update", "button", "number", "select") or not _mentions(entity, OVEN_TERMS):
        return None
    if str(entity.get("state", "")).lower() not in OVEN_ON_STATES:
        return None
    on_for = ctx.now - since
    if on_for < OVEN_WARN_AFTER_S:
        return None
    return Finding(
        rule="oven_on", category="kitchen",
        severity="critical" if on_for >= OVEN_CRITICAL_AFTER_S or ctx.away_since is not None else "warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=on_for,
        detail=f"On for {duration_label(on_for)}" + (" while everyone is away" if ctx.away_since is not None else ""),
    )


def _fridge_too_warm(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if _domain(entity) != "sensor" or _device_class(entity) != "temperature" or not _mentions(entity, FRIDGE_TERMS):
        return None
    reading = _celsius(entity.get("state"), (entity.get("attributes") or {}).get("unit_of_measurement"))
    if reading is None:
        return None
    freezer = _mentions(entity, ("freezer",))
    limit = FREEZER_WARM_C if freezer else FRIDGE_WARM_C
    if reading <= limit:
        return None
    return Finding(
        rule="fridge_warm", category="fridge", severity="critical" if freezer else "warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail=f"{'Freezer' if freezer else 'Fridge'} at {reading:.0f}°C — check the door and the food",
    )


def _hvac_empty_house(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if ctx.away_since is None or _domain(entity) != "climate":
        return None
    action = str((entity.get("attributes") or {}).get("hvac_action") or "")
    if action not in ("heating", "cooling"):
        return None
    away_for = ctx.now - ctx.away_since
    if away_for < EMPTY_HOUSE_HVAC_AFTER_S:
        return None
    return Finding(
        rule="hvac_empty_house", category="energy", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=away_for,
        detail=f"{'Heating' if action == 'heating' else 'Cooling'} an empty house for {duration_label(away_for)}",
    )


def _laundry_waiting(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if not _mentions(entity, LAUNDRY_TERMS) or str(entity.get("state", "")).lower() not in LAUNDRY_DONE_STATES:
        return None
    if laundry.kind_of(entity):
        return None  # washers and dryers have their own watch, which also sees short "finished" states
    waiting = ctx.now - since
    if waiting < LAUNDRY_WAITING_AFTER_S or waiting > LAUNDRY_FORGET_AFTER_S:
        return None
    return Finding(
        rule="laundry_waiting", category="laundry", severity="info",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=waiting,
        detail=f"Finished {duration_label(waiting)} ago — waiting to be emptied",
    )


def _bath_fan_on(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    if _domain(entity) not in ("fan", "switch") or entity.get("state") != "on" or not _mentions(entity, BATH_FAN_TERMS):
        return None
    if _domain(entity) == "switch" and not _mentions(entity, ("fan",)):
        return None
    on_for = ctx.now - since
    if on_for < BATH_FAN_WARN_AFTER_S:
        return None
    return Finding(
        rule="bath_fan_on", category="fan", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=on_for,
        detail=f"On for {duration_label(on_for)}",
    )


def _garage_light_on(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    """The garage light still on with the garage door shut."""
    if ctx.garage_closed_since is None or not _watched_light(entity, ctx) or not _mentions(entity, GARAGE_TERMS):
        return None
    forgotten_since = max(since, ctx.garage_closed_since)
    forgotten = ctx.now - forgotten_since
    if forgotten < GARAGE_LIGHT_WARN_AFTER_S:
        return None
    overdue = forgotten >= GARAGE_LIGHT_OFF_AFTER_S
    return Finding(
        rule="garage_light_on", category="light", severity="warning",
        entity_id=str(entity["entity_id"]), name=_name(entity), seconds=ctx.now - since,
        detail=f"On with the garage shut for {duration_label(forgotten)} — "
        + ("switching off now" if overdue else f"switches off at {_limit_label(GARAGE_LIGHT_OFF_AFTER_S)}"),
        action=("light", "turn_off"), action_at=forgotten_since + GARAGE_LIGHT_OFF_AFTER_S,
    )


def _car_needs_plug(entity: dict[str, Any], since: float, ctx: Context) -> Finding | None:
    """A plug-in car parked for the night with a low battery and no cable."""
    if _domain(entity) != "sensor" or _device_class(entity) != "battery" or not _is_car(entity):
        return None
    if ctx.car_plugged is not False or ctx.car_in_use or ctx.dark_since is None:
        return None
    try:
        level = float(entity.get("state"))
    except (TypeError, ValueError):
        return None
    if level > CAR_PLUG_BELOW_PCT or ctx.now - since < CAR_PARKED_AFTER_S or ctx.now - ctx.dark_since < CAR_DARK_AFTER_S:
        return None
    return Finding(
        rule="car_needs_plug", category="car", severity="info",
        entity_id=str(entity["entity_id"]), name="Plug in the car", seconds=ctx.now - since,
        detail=f"Battery at {level:.0f}% and not plugged in",
    )


RULES: tuple[Rule, ...] = (
    _garage_light_on,
    _light_left_on,
    _irrigation_in_frost,
    _irrigation_running,
    _space_heater_on,
    _open_after_dark,
    _window_open_in_rain,
    _open_while_away,
    _outdoor_light_in_daylight,
    _oven_on,
    _fridge_too_warm,
    _hvac_empty_house,
    _laundry_waiting,
    _bath_fan_on,
    _fridge_door_open,
    _garage_open,
    _lock_unlocked,
    _open_while_hvac,
    _away_and_on,
    _door_lit_room,
    _car_unlocked_garage_open,
    _car_needs_plug,
)


def _better(candidate: Finding, current: Finding) -> bool:
    """One finding per entity: the most severe, then the one that will act."""
    left, right = SEVERITY_RANK[candidate.severity], SEVERITY_RANK[current.severity]
    if left != right:
        return left < right
    return candidate.action is not None and current.action is None


def findings(states: Iterable[dict[str, Any]], now: float | None = None, settings: WatchSettings | None = None) -> list[Finding]:
    """Every current finding, most severe first, then longest-running."""
    moment = now if now is not None else time.time()
    states = list(states)
    ctx = build_context(states, moment, settings)
    by_entity: dict[str, Finding] = {}
    for entity in states:
        since = _parse_time(entity.get("last_changed"))
        if since is None or entity.get("state") in DEAD_STATES:
            continue
        for rule in RULES:
            found = rule(entity, since, ctx)
            if found is None:
                continue
            current = by_entity.get(found.entity_id)
            if current is None or _better(found, current):
                by_entity[found.entity_id] = found
    ordered = sorted(by_entity.values(), key=lambda item: (SEVERITY_RANK[item.severity], -item.seconds))
    return ordered


def due_actions(
    states: Iterable[dict[str, Any]], now: float | None = None, settings: WatchSettings | None = None
) -> list[tuple[str, str, str]]:
    """(domain, service, entity_id) for every finding whose action time has passed."""
    moment = now if now is not None else time.time()
    return [
        (item.action[0], item.action[1], item.entity_id)
        for item in findings(states, moment, settings)
        if item.action is not None and item.action_at is not None and item.action_at <= moment
    ]


def attention_items(states: Iterable[dict[str, Any]], now: float | None = None) -> list[dict[str, Any]]:
    """Health-list entries in the same shape as `home_health.attention_items`."""
    return [
        {
            "severity": item.severity,
            "category": item.category,
            "title": item.name,
            "detail": item.detail,
            "entityId": item.entity_id,
        }
        for item in findings(states, now)
    ]


# Findings a person may switch off in one tap from the Health page: things left running that are
# always safe to stop. Garages, locks, doors and the fridge need someone to go and look.
SWITCH_OFF_RULES = {
    "light_left_on", "away_and_on", "irrigation_running", "irrigation_frost", "space_heater_on",
    "outdoor_light_day", "bath_fan_on", "garage_light_on",
}
_OFF_SERVICE = {
    "light": ("light", "turn_off"),
    "media_player": ("media_player", "turn_off"),
    "switch": ("switch", "turn_off"),
    "valve": ("valve", "close_valve"),
    "fan": ("fan", "turn_off"),
}


def switch_off_targets(
    states: Iterable[dict[str, Any]], now: float | None = None, settings: WatchSettings | None = None
) -> list[tuple[str, str, str]]:
    """(domain, service, entity_id) for everything currently left on that is safe to switch off."""
    targets: list[tuple[str, str, str]] = []
    for item in findings(states, now, settings):
        if item.rule not in SWITCH_OFF_RULES:
            continue
        service = item.action or _OFF_SERVICE.get(item.entity_id.split(".", 1)[0])
        if service is not None:
            targets.append((service[0], service[1], item.entity_id))
    return targets


def thresholds() -> dict[str, float]:
    """The limits in force right now, including the household's own light switch-off time."""
    return {
        **THRESHOLDS,
        "lightWarnAfterSeconds": _settings.light_warn_s,
        "lightAutoOffAfterSeconds": _settings.light_auto_off_s,
    }


THRESHOLDS = {
    "lightWarnAfterSeconds": LIGHT_WARN_AFTER_S,
    "lightAutoOffAfterSeconds": LIGHT_AUTO_OFF_AFTER_S,
    "irrigationWarnAfterSeconds": IRRIGATION_WARN_AFTER_S,
    "irrigationAutoOffAfterSeconds": IRRIGATION_AUTO_OFF_AFTER_S,
    "fridgeCriticalAfterSeconds": FRIDGE_CRITICAL_AFTER_S,
    "garageWarnAfterSeconds": GARAGE_WARN_AFTER_S,
    "garageCriticalAfterSeconds": GARAGE_CRITICAL_AFTER_S,
    "lockWarnAfterSeconds": LOCK_WARN_AFTER_S,
    "hvacOpenWarnAfterSeconds": HVAC_OPEN_WARN_AFTER_S,
    "awayWarnAfterSeconds": AWAY_WARN_AFTER_S,
    "heaterWarnAfterSeconds": HEATER_WARN_AFTER_S,
    "heaterCriticalAfterSeconds": HEATER_CRITICAL_AFTER_S,
    "frostLimitCelsius": FROST_LIMIT_C,
}


# --- background loop ------------------------------------------------------

StatesFn = Callable[[], Awaitable[list[dict[str, Any]]]]
ServiceFn = Callable[[str, str, dict[str, Any]], Awaitable[Any]]


class HouseWatch:
    """Background loop that carries out due actions (switching things off)."""

    def __init__(
        self, get_states: StatesFn, call_service: ServiceFn, interval: float = CHECK_INTERVAL_S,
        store_path: Path | None = None,
        on_tick: Callable[[list[dict[str, Any]], float], Awaitable[None]] | None = None,
    ) -> None:
        self._get_states = get_states
        # Other per-minute observers (salt log, morning run) ride on the same state read.
        self._on_tick = on_tick
        self._call_service = call_service
        self._interval = interval
        self._failed_at: dict[str, float] = {}
        # Most recent automatic actions, newest first, for the status endpoint.
        self.recent: list[dict[str, Any]] = []
        # Findings seen while they lasted: when they started, ended, and how long they ran. This is
        # what the morning brief reads to say "the garage was open 40 min after dark last night",
        # and the weekly report counts. Kept on disk so a restart does not wipe the fortnight.
        self.journal: list[dict[str, Any]] = []
        self.actions: list[dict[str, Any]] = []
        self._open: dict[tuple[str, str], dict[str, Any]] = {}
        self._store_path = store_path
        self._dirty = False
        self._load()

    def _load(self) -> None:
        if self._store_path is None or not self._store_path.is_file():
            return
        try:
            stored = json.loads(self._store_path.read_text())
        except (OSError, ValueError) as error:
            logger.warning("Could not read the house watch journal: %s", error)
            return
        if isinstance(stored, dict):
            self.journal = [entry for entry in stored.get("journal", []) if isinstance(entry, dict) and "startedAt" in entry]
            self.actions = [entry for entry in stored.get("actions", []) if isinstance(entry, dict) and "at" in entry]

    def _save(self) -> None:
        if self._store_path is None or not self._dirty:
            return
        from .atomic import write_text_atomic

        try:
            write_text_atomic(self._store_path, json.dumps({"journal": self.journal, "actions": self.actions}))
            self._dirty = False
        except OSError as error:
            logger.warning("Could not save the house watch journal: %s", error)

    def _record(self, current: list[Finding], moment: float) -> None:
        seen: set[tuple[str, str]] = set()
        for item in current:
            key = (item.rule, item.entity_id)
            seen.add(key)
            entry = self._open.get(key)
            if entry is None:
                self._open[key] = {
                    "rule": item.rule, "category": item.category, "severity": item.severity,
                    "entityId": item.entity_id, "name": item.name, "detail": item.detail,
                    "startedAt": moment - item.seconds,
                }
            else:
                entry["detail"] = item.detail
                if SEVERITY_RANK[item.severity] < SEVERITY_RANK[entry["severity"]]:
                    entry["severity"] = item.severity
        for key in [key for key in self._open if key not in seen]:
            entry = self._open.pop(key)
            self.journal.append({**entry, "endedAt": moment})
            self._dirty = True
        cutoff = moment - JOURNAL_KEEP_S
        self.journal = [entry for entry in self.journal if entry["endedAt"] >= cutoff][-JOURNAL_MAX:]
        self.actions = [action for action in self.actions if action["at"] >= cutoff][-JOURNAL_MAX:]

    def report_journal(self) -> list[dict[str, Any]]:
        """Finished and running entries with raw float times, for the weekly report."""
        return [*self.journal, *({**entry, "endedAt": None} for entry in self._open.values())]

    def journal_entries(self, now: float | None = None) -> list[dict[str, Any]]:
        """Finished and still-running findings, newest first, with ISO times and durations."""
        moment = now if now is not None else time.time()
        rows = [*self.journal, *({**entry, "endedAt": None} for entry in self._open.values())]
        result = []
        for entry in rows:
            ended = entry["endedAt"]
            result.append({
                **{key: value for key, value in entry.items() if key not in ("startedAt", "endedAt")},
                "startedAt": _iso(entry["startedAt"]),
                "endedAt": _iso(ended) if ended is not None else None,
                "seconds": round((ended if ended is not None else moment) - entry["startedAt"]),
                "ongoing": ended is None,
            })
        result.sort(key=lambda entry: entry["startedAt"], reverse=True)
        return result

    async def check_once(self, now: float | None = None) -> list[str]:
        """One pass: note what is going on and carry out every due action. Returns the entity ids acted on."""
        moment = now if now is not None else time.time()
        states = await self._get_states()
        current = findings(states, moment)
        self._record(current, moment)
        if self._on_tick is not None:
            try:
                await self._on_tick(states, moment)
            except Exception as error:  # noqa: BLE001 - an observer failing must not stop the switch-offs
                logger.warning("House watch observer failed: %s", error)
        due = [
            (item.action[0], item.action[1], item.entity_id)
            for item in current
            if item.action is not None and item.action_at is not None and item.action_at <= moment
        ]
        acted: list[str] = []
        names = {item.entity_id: item.name for item in current}
        for domain, service, entity_id in due:
            failed = self._failed_at.get(entity_id)
            if failed is not None and moment - failed < RETRY_AFTER_S:
                continue
            try:
                await self._call_service(domain, service, {"entity_id": entity_id})
            except Exception as error:  # noqa: BLE001 - one bad device must not stop the rest
                self._failed_at[entity_id] = moment
                logger.warning("House watch could not run %s.%s on %s: %s", domain, service, entity_id, error)
                continue
            self._failed_at.pop(entity_id, None)
            acted.append(entity_id)
            self.recent.insert(0, {"entityId": entity_id, "name": names.get(entity_id, entity_id), "service": f"{domain}.{service}", "at": _iso(moment)})
            self.actions.append({"entityId": entity_id, "name": names.get(entity_id, entity_id), "service": f"{domain}.{service}", "at": moment})
            self._dirty = True
            logger.info("House watch ran %s.%s on %s", domain, service, entity_id)
        del self.recent[20:]
        self._save()
        return acted

    async def run(self) -> None:
        while True:
            try:
                await self.check_once()
                heartbeat.beat("house_watch")
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 - Home Assistant down; try next tick
                logger.debug("House watch check skipped: %s", error)
            await asyncio.sleep(self._interval)

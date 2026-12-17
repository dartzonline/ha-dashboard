"""Holiday lights: a group of switches and lights, each on its own evening schedule.

Grew out of sun_switches.py (the lawn plug from sunset to sunrise). Each member has a schedule:

- ``sunset-sunrise``: on while Home Assistant's ``sun.sun`` is below the horizon;
- ``sunset-time``: from sunset until a set time ("sunset to 11:00 pm"), which may be after midnight;
- ``time-time``: between two times, across midnight if the end is earlier than the start;
- ``always``: on all the time.

The group can have a season (say Nov 20 - Jan 6) outside which it does nothing at all.

The rules are the ones sun_switches had. While a member's window is open and it is off, it is
switched on. When the window closes it is switched off once, so switching it on by hand in the
day is left alone. A member owed that "off" while it is unreachable gets it when it comes back.

A night runs from noon to noon, so "tonight" still means last evening at 2 am. "Skip tonight"
keeps the whole group off until the next noon. Runtime (hours lit, watt-hours) is counted once a
minute, tonight and this season, from a power sensor when the device has one and from a watts
estimate (default 50 W) when it does not.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from . import heartbeat, local_time, panel_lock, sun_switches
from .atomic import write_text_atomic

logger = logging.getLogger(__name__)

DEFAULT_WATTS = 50.0
SAVE_EVERY_TICKS = 5
MAX_TICK_GAP_S = 120.0
_FESTIVE = re.compile(r"christmas|xmas|holiday|tree|string_lights|string lights|festive|garland|wreath", re.I)

ServiceFn = Callable[[str, str, dict[str, Any]], Awaitable[Any]]

_HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
_MMDD = r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"
_MEMBER_ID = r"^(switch|light)\.[a-z0-9_]+$"


# --- payloads ------------------------------------------------------------------------------


class Schedule(BaseModel):
    kind: Literal["sunset-sunrise", "sunset-time", "time-time", "always"] = "sunset-sunrise"
    on: str | None = Field(default=None, pattern=_HHMM)
    off: str | None = Field(default=None, pattern=_HHMM)

    @model_validator(mode="after")
    def _times_present(self) -> "Schedule":
        if self.kind in ("sunset-time", "time-time") and not self.off:
            raise ValueError("Choose when the lights go off")
        if self.kind == "time-time" and not self.on:
            raise ValueError("Choose when the lights come on")
        if self.kind == "time-time" and self.on == self.off:
            raise ValueError("The on and off times are the same")
        return self


class Member(BaseModel):
    entityId: str = Field(pattern=_MEMBER_ID)
    name: str | None = Field(default=None, max_length=40)
    schedule: Schedule = Field(default_factory=Schedule)
    watts: float | None = Field(default=None, ge=0, le=5000, allow_inf_nan=False)


class Season(BaseModel):
    enabled: bool = True
    start: str = Field(default="11-20", pattern=_MMDD)
    end: str = Field(default="01-06", pattern=_MMDD)


class GroupPayload(BaseModel):
    enabled: bool = True
    members: list[Member] = Field(default_factory=list, max_length=30)
    season: Season | None = None

    @model_validator(mode="after")
    def _unique(self) -> "GroupPayload":
        ids = [member.entityId for member in self.members]
        if len(ids) != len(set(ids)):
            raise ValueError("A light is in the group twice")
        return self


class SkipRequest(BaseModel):
    skip: bool = True


class AllRequest(BaseModel):
    on: bool


class AddRequest(BaseModel):
    entityId: str = Field(pattern=_MEMBER_ID)
    name: str | None = Field(default=None, max_length=40)
    schedule: Schedule = Field(default_factory=Schedule)
    watts: float | None = Field(default=None, ge=0, le=5000, allow_inf_nan=False)


# --- schedule maths (pure) -----------------------------------------------------------------


def night_of(now: datetime) -> date:
    """The night a moment belongs to: noon to noon, named by the evening it starts on."""
    return (now - timedelta(hours=12)).date()


def _minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def _since_noon(minutes_of_day: int) -> int:
    return (minutes_of_day - 720) % 1440


def _mmdd(text: str) -> tuple[int, int]:
    month, day = text.split("-")
    return int(month), int(day)


def in_season(season: dict[str, Any] | None, day: date) -> bool:
    if not season or not season.get("enabled", True):
        return True
    start, end, key = _mmdd(season["start"]), _mmdd(season["end"]), (day.month, day.day)
    return start <= key <= end if start <= end else key >= start or key <= end


def season_key(season: dict[str, Any] | None, day: date) -> str:
    """Names the season a day falls in (its first day), so totals restart each year."""
    if not season or not season.get("enabled", True):
        return "all"
    start_month, start_day = _mmdd(season["start"])
    end_key = _mmdd(season["end"])
    year = day.year
    wraps = (start_month, start_day) > end_key
    if wraps and (day.month, day.day) <= end_key:
        year -= 1
    elif not wraps and (day.month, day.day) < (start_month, start_day):
        year -= 1
    try:
        return date(year, start_month, start_day).isoformat()
    except ValueError:  # Feb 29 in a short year
        return date(year, start_month, 28).isoformat()


def _season_day(schedule: dict[str, Any], now: datetime) -> date:
    """Overnight windows count by the night they started on, so the last night runs to the end."""
    kind = schedule.get("kind")
    if kind == "always":
        return now.date()
    if kind == "time-time" and _minutes(schedule["on"]) < _minutes(schedule["off"]):
        return now.date()
    return night_of(now)


def window_open(schedule: dict[str, Any], now: datetime, sun_down: bool | None) -> bool | None:
    """Whether a schedule wants the light on now; None when it depends on the sun and that is unknown."""
    kind = schedule.get("kind", "sunset-sunrise")
    if kind == "always":
        return True
    current = now.hour * 60 + now.minute
    if kind == "time-time":
        start, end = _minutes(schedule["on"]), _minutes(schedule["off"])
        return start <= current < end if start < end else current >= start or current < end
    if sun_down is None:
        return None
    if kind == "sunset-time":
        # Counted from noon, sunset comes before the off time and the off time before the next noon.
        return sun_down and _since_noon(current) < _since_noon(_minutes(schedule["off"]))
    return sun_down


def member_status(member: dict[str, Any], group: dict[str, Any], now: datetime, sun_down: bool | None) -> str:
    """on | off | out (season over) | skipped | unknown (sun not known) | paused (group switched off)."""
    if not group.get("enabled", True):
        return "paused"
    schedule = member.get("schedule") or {"kind": "sunset-sunrise"}
    if not in_season(group.get("season"), _season_day(schedule, now)):
        return "out"
    is_open = window_open(schedule, now, sun_down)
    if is_open is None:
        return "unknown"
    if group.get("skipNight") == night_of(now).isoformat():
        return "skipped"
    return "on" if is_open else "off"


def _parse_time(value: Any, zone: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(zone) if zone is not None else parsed


def _next_at(hhmm: str, after: datetime) -> datetime:
    minutes = _minutes(hhmm)
    moment = after.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)
    return moment if moment > after else moment + timedelta(days=1)


def _last_at(hhmm: str, before: datetime) -> datetime:
    moment = _next_at(hhmm, before)
    return moment - timedelta(days=1)


def tonight_window(schedule: dict[str, Any], now: datetime, sun: dict[str, Any] | None) -> tuple[datetime | None, datetime | None]:
    """When the current (or next) window opens and closes. (None, None) for "always"."""
    kind = schedule.get("kind", "sunset-sunrise")
    if kind == "always":
        return None, None
    if kind == "time-time":
        start = _last_at(schedule["on"], now)
        end = _next_at(schedule["off"], start)
        if end <= now:
            start = _next_at(schedule["on"], now)
            end = _next_at(schedule["off"], start)
        return start, end
    attributes = (sun or {}).get("attributes") or {}
    next_setting = _parse_time(attributes.get("next_setting"), now.tzinfo)
    next_rising = _parse_time(attributes.get("next_rising"), now.tzinfo)
    if next_setting is None or next_rising is None:
        return None, None
    sun_down = (sun or {}).get("state") == "below_horizon"
    sunset = next_setting - timedelta(days=1) if sun_down else next_setting
    if kind == "sunset-sunrise":
        return sunset, next_rising
    end = _next_at(schedule["off"], sunset)
    if end <= now:
        return next_setting, _next_at(schedule["off"], next_setting)
    return sunset, end


def energy_cost(watt_hours: float, rate_per_kwh: float) -> float:
    return round(watt_hours / 1000 * rate_per_kwh, 2)


def power_sensor_for(entity_id: str, by_id: dict[str, dict[str, Any]]) -> str | None:
    """A watts sensor on the same device, found by Home Assistant's naming (`sensor.<object>_power`)."""
    object_id = entity_id.split(".", 1)[1]
    for candidate in (f"sensor.{object_id}_power", f"sensor.{object_id}_current_consumption"):
        entity = by_id.get(candidate)
        if entity and str((entity.get("attributes") or {}).get("unit_of_measurement")) in ("W", "kW"):
            return candidate
    return None


def power_reading(sensor_id: str | None, by_id: dict[str, dict[str, Any]]) -> float | None:
    if not sensor_id:
        return None
    entity = by_id.get(sensor_id) or {}
    try:
        value = float(entity.get("state"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if value != value or value < 0:
        return None
    return value * 1000 if (entity.get("attributes") or {}).get("unit_of_measurement") == "kW" else value


def is_festive(entity: dict[str, Any]) -> bool:
    name = str((entity.get("attributes") or {}).get("friendly_name") or "")
    return bool(_FESTIVE.search(f"{entity.get('entity_id', '')} {name}"))


def can_offer(item: dict[str, Any], group: dict[str, Any]) -> bool:
    """Whether a newly approved discovery tile (or proposal) should be offered "Add to Holiday lights".

    `item` is a discovery proposal or tile: it needs `entityId`, and a proposal's `festive` flag is
    honoured when present.
    """
    entity_id = str(item.get("entityId") or "")
    if not re.match(_MEMBER_ID, entity_id):
        return False
    if any(member.get("entityId") == entity_id for member in group.get("members") or []):
        return False
    if "festive" in item:
        return bool(item["festive"])
    return bool(_FESTIVE.search(f"{entity_id} {item.get('label') or ''}"))


def migrate(overrides: dict[str, Any]) -> dict[str, Any]:
    """The first group: whatever ran sunset to sunrise before (the lawn plug by default)."""
    return {
        "enabled": True,
        "members": [
            {"entityId": entity_id, "name": None, "schedule": {"kind": "sunset-sunrise", "on": None, "off": None}, "watts": None}
            for entity_id in sun_switches.switches_from_overrides(overrides)
        ],
        "season": None,
        "skipNight": None,
        "runtime": {},
    }


# --- the keeper ----------------------------------------------------------------------------


class HolidayLights:
    def __init__(self, store_path: Path, call_service: ServiceFn, get_overrides: Callable[[], dict[str, Any]]) -> None:
        self._path = store_path
        self._call_service = call_service
        self._get_overrides = get_overrides
        self._lock = asyncio.Lock()
        self._group: dict[str, Any] | None = None
        self._was_open: dict[str, bool] = {}  # entity id -> window open at the last look
        self._owed_off: set[str] = set()
        self._last_seen: dict[str, str] = {}  # entity id -> state at the last look
        self._last_tick: float | None = None
        self._ticks_since_save = 0

    # --- storage ---

    def group(self) -> dict[str, Any]:
        if self._group is not None:
            return self._group
        try:
            data = json.loads(self._path.read_text())
        except FileNotFoundError:
            data = migrate(self._get_overrides())
            write_text_atomic(self._path, json.dumps(data, indent=1))
        except (OSError, ValueError):
            logger.warning("Holiday lights file unreadable; starting from the old sunset switches")
            data = migrate(self._get_overrides())
        if not isinstance(data, dict):
            data = migrate(self._get_overrides())
        data.setdefault("enabled", True)
        data.setdefault("members", [])
        data.setdefault("season", None)
        data.setdefault("skipNight", None)
        data.setdefault("runtime", {})
        self._group = data
        return data

    def _save(self) -> None:
        if self._group is not None:
            write_text_atomic(self._path, json.dumps(self._group, indent=1))
        self._ticks_since_save = 0

    # --- the minute tick ---

    async def tick(self, states: list[dict[str, Any]], now: datetime) -> None:
        heartbeat.beat("holiday_lights")
        async with self._lock:
            group = self.group()
            by_id = {str(entity.get("entity_id")): entity for entity in states}
            sun = (by_id.get("sun.sun") or {}).get("state")
            sun_down = True if sun == "below_horizon" else False if sun == "above_horizon" else None
            self._count_runtime(group, by_id, now)
            members = group.get("members") or []
            ids = {member["entityId"] for member in members}
            self._was_open = {key: value for key, value in self._was_open.items() if key in ids}
            self._owed_off &= ids
            for member in members:
                await self._keep(member, member_status(member, group, now, sun_down), (by_id.get(member["entityId"]) or {}).get("state"))
            self._ticks_since_save += 1
            if self._ticks_since_save >= SAVE_EVERY_TICKS:
                self._save()

    async def _keep(self, member: dict[str, Any], status: str, state: Any) -> None:
        entity_id = member["entityId"]
        if status in ("unknown", "paused"):
            return
        is_open = status == "on"
        before = self._was_open.get(entity_id)
        # Owed one "off" when the window closes, or at the first look after a restart outside it.
        # Outside the season nothing is switched off after a restart: the group does nothing then.
        if not is_open and (before is True or (before is None and status != "out")):
            self._owed_off.add(entity_id)
        if is_open:
            self._owed_off.discard(entity_id)
        self._was_open[entity_id] = is_open
        if is_open and state == "off":
            await self._switch("turn_on", entity_id)
        elif entity_id in self._owed_off and state in ("on", "off"):
            if state == "off" or await self._switch("turn_off", entity_id):
                self._owed_off.discard(entity_id)

    def _count_runtime(self, group: dict[str, Any], by_id: dict[str, dict[str, Any]], now: datetime) -> None:
        moment = now.timestamp()
        gap = MAX_TICK_GAP_S / 2 if self._last_tick is None else min(max(moment - self._last_tick, 0.0), MAX_TICK_GAP_S)
        self._last_tick = moment
        runtime = group.setdefault("runtime", {})
        night = night_of(now).isoformat()
        season = season_key(group.get("season"), night_of(now))
        rows: dict[str, dict[str, Any]] = runtime.setdefault("members", {})
        if runtime.get("night") != night:
            runtime["night"] = night
            for row in rows.values():
                row.update(tonightS=0.0, tonightWh=0.0, litAt=None)
        if runtime.get("season") != season:
            runtime["season"] = season
            for row in rows.values():
                row.update(seasonS=0.0, seasonWh=0.0)
        for member in group.get("members") or []:
            entity_id = member["entityId"]
            row = rows.setdefault(entity_id, {"tonightS": 0.0, "tonightWh": 0.0, "seasonS": 0.0, "seasonWh": 0.0, "litAt": None})
            state = (by_id.get(entity_id) or {}).get("state")
            if state == "on" and self._last_seen.get(entity_id) != "on" and not row.get("litAt"):
                row["litAt"] = moment
            if state is not None:
                self._last_seen[entity_id] = str(state)
            if state != "on":
                continue
            watts = power_reading(power_sensor_for(entity_id, by_id), by_id)
            if watts is None:
                watts = member.get("watts") if member.get("watts") is not None else DEFAULT_WATTS
            row["tonightS"] = row.get("tonightS", 0.0) + gap
            row["seasonS"] = row.get("seasonS", 0.0) + gap
            row["tonightWh"] = row.get("tonightWh", 0.0) + watts * gap / 3600
            row["seasonWh"] = row.get("seasonWh", 0.0) + watts * gap / 3600

    async def _switch(self, service: str, entity_id: str) -> bool:
        try:
            await self._call_service(entity_id.split(".")[0], service, {"entity_id": entity_id})
            return True
        except Exception:
            logger.warning("Holiday lights: %s failed for %s", service, entity_id, exc_info=True)
            return False

    # --- decisions ---

    async def configure(self, payload: GroupPayload) -> None:
        async with self._lock:
            group = self.group()
            group["enabled"] = payload.enabled
            group["members"] = [member.model_dump(mode="json") for member in payload.members]
            group["season"] = payload.season.model_dump(mode="json") if payload.season else None
            self._save()

    async def add(self, request: AddRequest) -> bool:
        """Adds a member; False when it was already in the group."""
        async with self._lock:
            group = self.group()
            if any(member["entityId"] == request.entityId for member in group["members"]):
                return False
            if len(group["members"]) >= 30:
                raise ValueError("The group is full (30 lights)")
            group["members"].append(Member(**request.model_dump()).model_dump(mode="json"))
            self._save()
            return True

    async def remove(self, entity_id: str) -> None:
        async with self._lock:
            group = self.group()
            group["members"] = [member for member in group["members"] if member["entityId"] != entity_id]
            self._save()

    def skip_target(self, now: datetime, states: list[dict[str, Any]]) -> str:
        """The night "Skip tonight" means: the one under way if any light's window is open, else this evening."""
        group = self.group()
        by_id = {str(entity.get("entity_id")): entity for entity in states}
        sun = (by_id.get("sun.sun") or {}).get("state")
        sun_down = True if sun == "below_horizon" else False if sun == "above_horizon" else None
        plain = {**group, "skipNight": None}
        if any(member_status(member, plain, now, sun_down) == "on" for member in group["members"]):
            return night_of(now).isoformat()
        return now.date().isoformat() if now.hour < 12 else night_of(now).isoformat()

    async def skip(self, skip: bool, now: datetime, states: list[dict[str, Any]]) -> None:
        async with self._lock:
            group = self.group()
            group["skipNight"] = self.skip_target(now, states) if skip else None
            self._save()

    async def all_switch(self, on: bool, now: datetime, states: list[dict[str, Any]]) -> list[str]:
        """Every member on (clears a skip) or off (skips the night under way, so they stay off)."""
        async with self._lock:
            group = self.group()
            failed: list[str] = []
            if on:
                group["skipNight"] = None
            else:
                by_id = {str(entity.get("entity_id")): entity for entity in states}
                sun = (by_id.get("sun.sun") or {}).get("state")
                sun_down = True if sun == "below_horizon" else False if sun == "above_horizon" else None
                plain = {**group, "skipNight": None}
                if any(member_status(member, plain, now, sun_down) == "on" for member in group["members"]):
                    group["skipNight"] = night_of(now).isoformat()
            self._save()
            for member in group["members"]:
                entity_id = member["entityId"]
                if not await self._switch("turn_on" if on else "turn_off", entity_id):
                    failed.append(entity_id)
                elif not on:
                    self._owed_off.discard(entity_id)
            return failed

    # --- the page ---

    def report(self, states: list[dict[str, Any]], now: datetime, rate_per_kwh: float) -> dict[str, Any]:
        group = self.group()
        by_id = {str(entity.get("entity_id")): entity for entity in states}
        sun_entity = by_id.get("sun.sun")
        sun = (sun_entity or {}).get("state")
        sun_down = True if sun == "below_horizon" else False if sun == "above_horizon" else None
        runtime = group.get("runtime") or {}
        rows: dict[str, dict[str, Any]] = runtime.get("members") or {}
        if runtime.get("night") != night_of(now).isoformat():  # no tick yet tonight: last night's counts are not tonight's
            rows = {key: {**value, "tonightS": 0.0, "tonightWh": 0.0, "litAt": None} for key, value in rows.items()}
        members = []
        for member in group.get("members") or []:
            entity_id = member["entityId"]
            entity = by_id.get(entity_id)
            row = rows.get(entity_id) or {}
            sensor = power_sensor_for(entity_id, by_id)
            status = member_status(member, group, now, sun_down)
            start, end = tonight_window(member.get("schedule") or {}, now, sun_entity) if status not in ("out", "paused") else (None, None)
            watts_now = power_reading(sensor, by_id)
            members.append({
                **member,
                "label": member.get("name") or ((entity or {}).get("attributes") or {}).get("friendly_name") or entity_id,
                "state": (entity or {}).get("state", "missing"),
                "status": status,
                "tonightOn": start.isoformat() if start else None,
                "tonightOff": end.isoformat() if end else None,
                "litAt": datetime.fromtimestamp(row["litAt"], now.tzinfo).isoformat() if row.get("litAt") else None,
                "hoursTonight": round(row.get("tonightS", 0.0) / 3600, 2),
                "hoursSeason": round(row.get("seasonS", 0.0) / 3600, 1),
                "costTonight": energy_cost(row.get("tonightWh", 0.0), rate_per_kwh),
                "costSeason": energy_cost(row.get("seasonWh", 0.0), rate_per_kwh),
                "powerSensor": sensor,
                "wattsNow": watts_now,
                "wattsUsed": member.get("watts") if member.get("watts") is not None else DEFAULT_WATTS,
                "wattsSource": "sensor" if sensor else "set" if member.get("watts") is not None else "default",
            })
        season = group.get("season")
        return {
            "enabled": group.get("enabled", True),
            "season": season,
            "inSeason": in_season(season, night_of(now)),
            "skipTonight": group.get("skipNight") == night_of(now).isoformat() or group.get("skipNight") == self.skip_target(now, states),
            "ratePerKwh": rate_per_kwh,
            "members": members,
            "totals": {
                "hoursTonight": round(sum(item["hoursTonight"] for item in members), 2),
                "costTonight": round(sum(item["costTonight"] for item in members), 2),
                "costSeason": round(sum(item["costSeason"] for item in members), 2),
                "on": sum(1 for item in members if item["state"] == "on"),
            },
        }

    def suggestions(self, states: list[dict[str, Any]]) -> list[dict[str, str]]:
        """Festive-looking switches and lights not in the group yet, for the editor."""
        inside = {member["entityId"] for member in self.group().get("members") or []}
        found = []
        for entity in states:
            entity_id = str(entity.get("entity_id", ""))
            if re.match(_MEMBER_ID, entity_id) and entity_id not in inside and is_festive(entity):
                found.append({"entityId": entity_id, "label": str((entity.get("attributes") or {}).get("friendly_name") or entity_id)})
        return sorted(found, key=lambda item: item["label"].lower())


async def home_now(get_config: Callable[[], Awaitable[dict[str, Any]]]) -> datetime:
    return datetime.now(await local_time.home_zone(get_config))


# --- the API -------------------------------------------------------------------------------


def build_router(
    keeper: HolidayLights,
    get_states: Callable[[], Awaitable[list[dict[str, Any]]]],
    get_now: Callable[[], Awaitable[datetime]],
    get_rate: Callable[[], float],
) -> APIRouter:
    router = APIRouter(prefix="/api/holiday-lights", tags=["holiday-lights"])

    async def read_states() -> list[dict[str, Any]]:
        try:
            return await get_states()
        except Exception as error:  # noqa: BLE001 - Home Assistant down
            raise HTTPException(502, "Could not read Home Assistant") from error

    async def report() -> dict[str, Any]:
        return keeper.report(await read_states(), await get_now(), get_rate())

    @router.get("")
    async def holiday_lights() -> dict[str, Any]:
        return await report()

    @router.put("", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def save_holiday_lights(payload: GroupPayload) -> dict[str, Any]:
        await keeper.configure(payload)
        return await report()

    @router.post("/skip", dependencies=[Depends(panel_lock.require_unlock("routines"))])
    async def skip_tonight(request: SkipRequest) -> dict[str, Any]:
        await keeper.skip(request.skip, await get_now(), await read_states())
        return await report()

    @router.post("/all", dependencies=[Depends(panel_lock.require_unlock("routines"))])
    async def all_lights(request: AllRequest) -> dict[str, Any]:
        failed = await keeper.all_switch(request.on, await get_now(), await read_states())
        return {**(await report()), "failed": failed}

    @router.post("/members", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def add_member(request: AddRequest) -> dict[str, Any]:
        """Adds a light (e.g. from the new-device approval card). Already in the group is fine."""
        try:
            added = await keeper.add(request)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return {**(await report()), "added": added}

    @router.delete("/members/{entity_id}", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def remove_member(entity_id: str) -> dict[str, Any]:
        await keeper.remove(entity_id)
        return await report()

    @router.get("/suggestions")
    async def suggestions() -> dict[str, Any]:
        return {"suggestions": keeper.suggestions(await read_states())}

    @router.get("/offer")
    async def offer(entityId: str, label: str | None = None, festive: bool | None = None) -> dict[str, Any]:
        """Whether to show "Add to Holiday lights" for a device just approved."""
        item: dict[str, Any] = {"entityId": entityId, "label": label}
        if festive is not None:
            item["festive"] = festive
        return {"offer": can_offer(item, keeper.group())}

    return router

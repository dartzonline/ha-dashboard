"""House habits: the fridge door, the pantry light, the thermostat flip-flopping, and batteries.

Each is read from a week of Home Assistant history (the recorder keeps about ten days), counted per
local day, and compared with the household's own usual rather than a made-up norm.

* **Fridge door.** Openings per day (each change to "on"). "Usual" is the median of the previous
  complete days, so one party does not move it.
* **Pantry light.** Minutes on today, and how many times this week it stayed on longer than
  `PANTRY_LONG_MIN` minutes (the "left on" pattern). The panel offers the "Pantry light off" rule.
* **Thermostat flip-flop.** Switches between heating and cooling (the thermostat's state is its
  mode), per day. Three or more in a day is a flip-flop: the heat and cool set points are too close,
  or something keeps changing the mode.
* **Batteries.** Every battery sensor at or under `BATTERY_LOW`, lowest first, with the day the
  household last marked it replaced (kept in `battery-log.json`).
"""

from __future__ import annotations

import json
import statistics
import threading
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, Iterable

from .atomic import write_text_atomic

FRIDGE_DOOR = "binary_sensor.refrigerator_door"
PANTRY_LIGHT = "light.smart_wi_fi_switch_2"
THERMOSTAT = "climate.mainfoor_thermostat"
DAYS = 7
PANTRY_LONG_MIN = 15
FLIP_DAY = 3
BATTERY_LOW = 30.0
BATTERY_CRITICAL = 15.0
_HEAT = {"heat"}
_COOL = {"cool"}

Point = tuple[float, str]


def _day(moment: float, zone: tzinfo | None) -> date:
    return datetime.fromtimestamp(moment, zone).date()


def _days(today: date, count: int = DAYS) -> list[date]:
    return [today - timedelta(days=offset) for offset in range(count - 1, -1, -1)]


def _usual(values: list[int | float]) -> float | None:
    """Median of the complete days before today (today is still running)."""
    earlier = values[:-1]
    return round(statistics.median(earlier), 1) if len(earlier) >= 3 else None


def openings(points: Iterable[Point], zone: tzinfo | None, today: date) -> dict[str, Any]:
    """Fridge door openings per day for the last `DAYS` days, oldest first."""
    days = _days(today)
    counts = {day: 0 for day in days}
    previous: str | None = None
    for moment, state in sorted(points):
        if state == "on" and previous == "off":
            day = _day(moment, zone)
            if day in counts:
                counts[day] += 1
        if state in ("on", "off"):
            previous = state
    per_day = [counts[day] for day in days]
    # A day with no openings at all is a day with no history (the sensor was offline, or before
    # the recorder had it), not a day nobody ate; it would drag the usual down.
    usual = _usual([count for count in per_day[:-1] if count > 0] + [per_day[-1]])
    return {
        "today": per_day[-1],
        "perDay": [{"date": day.isoformat(), "count": counts[day]} for day in days],
        "usual": usual,
        "busier": usual is not None and per_day[-1] > usual * 1.3 and per_day[-1] - usual >= 5,
    }


def light_sessions(points: Iterable[Point], zone: tzinfo | None, now: float, today: date) -> dict[str, Any]:
    """How long a light was on today, and how often this week it stayed on past `PANTRY_LONG_MIN`."""
    days = set(_days(today))
    on_since: float | None = None
    minutes_today = 0.0
    long_sessions = 0
    longest_today = 0.0
    midnight = datetime.combine(today, datetime.min.time(), zone).timestamp()

    def close(start: float, end: float) -> None:
        nonlocal minutes_today, long_sessions, longest_today
        if _day(start, zone) in days and (end - start) / 60 >= PANTRY_LONG_MIN:
            long_sessions += 1
        overlap = max(0.0, end - max(start, midnight))
        minutes_today += overlap / 60
        if overlap:
            longest_today = max(longest_today, (end - max(start, midnight)) / 60)

    for moment, state in sorted(points):
        if state == "on" and on_since is None:
            on_since = moment
        elif state != "on" and on_since is not None:
            close(on_since, moment)
            on_since = None
    on_now = on_since is not None
    if on_since is not None:
        close(on_since, now)
    return {
        "onNow": on_now,
        "onForMin": round((now - on_since) / 60) if on_since is not None else 0,
        "minutesToday": round(minutes_today),
        "longestTodayMin": round(longest_today),
        "longSessions": long_sessions,
        "longMinutes": PANTRY_LONG_MIN,
    }


def flips(points: Iterable[Point], zone: tzinfo | None, today: date) -> dict[str, Any]:
    """Heat <-> cool switches per day (any other mode in between still counts as one switch)."""
    days = _days(today)
    counts = {day: 0 for day in days}
    side: str | None = None
    for moment, state in sorted(points):
        now_side = "heat" if state in _HEAT else "cool" if state in _COOL else None
        if now_side is None:
            continue
        if side is not None and now_side != side:
            day = _day(moment, zone)
            if day in counts:
                counts[day] += 1
        side = now_side
    per_day = [counts[day] for day in days]
    week = sum(per_day)
    flip_days = sum(1 for count in per_day if count >= FLIP_DAY)
    if per_day[-1] >= FLIP_DAY or flip_days >= 2:
        status, advice = "flip-flop", "Heat and cool keep taking turns. Widen the gap between the heat and cool set points (at least 4°F), or check what keeps changing the mode."
    elif week:
        status, advice = "ok", "Switches between heat and cool now and then, as the weather turns."
    else:
        status, advice = "steady", "No switching between heat and cool this week."
    return {
        "today": per_day[-1],
        "week": week,
        "perDay": [{"date": day.isoformat(), "count": counts[day]} for day in days],
        "flipDays": flip_days,
        "status": status,
        "advice": advice,
    }


# --- batteries ------------------------------------------------------------------------------


class BatteryLog:
    """When each battery was last marked replaced (`{entity_id: "YYYY-MM-DD"}`)."""

    def __init__(self, path: Path | None) -> None:
        self._path = path
        self._lock = threading.Lock()

    def load(self) -> dict[str, str]:
        if self._path is None:
            return {}
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            return {}
        return {str(key): str(value) for key, value in data.items()} if isinstance(data, dict) else {}

    def mark(self, entity_id: str, day: date) -> dict[str, str]:
        with self._lock:
            data = self.load()
            data[entity_id] = day.isoformat()
            if self._path is not None:
                write_text_atomic(self._path, json.dumps(data))
            return data


def _level(entity: dict[str, Any]) -> float | None:
    try:
        return float(entity.get("state"))
    except (TypeError, ValueError):
        return None


def batteries(states: Iterable[dict[str, Any]], replaced: dict[str, str]) -> list[dict[str, Any]]:
    """Battery sensors at or under `BATTERY_LOW`, lowest first."""
    rows = []
    for entity in states:
        attributes = entity.get("attributes") or {}
        entity_id = str(entity.get("entity_id", ""))
        if not entity_id.startswith("sensor.") or attributes.get("device_class") != "battery":
            continue
        level = _level(entity)
        if level is None or level > BATTERY_LOW:
            continue
        name = str(attributes.get("friendly_name") or entity_id)
        for suffix in (" Battery level", " battery level", " Battery", " battery"):
            if name.endswith(suffix) and len(name) > len(suffix):
                name = name[: -len(suffix)]
                break
        rows.append({
            "entityId": entity_id,
            "name": name,
            "level": round(level),
            "severity": "critical" if level <= BATTERY_CRITICAL else "low",
            "replacedOn": replaced.get(entity_id),
        })
    return sorted(rows, key=lambda row: row["level"])

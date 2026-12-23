"""Things that are slowly failing, gathered into one weekly note instead of many alerts.

* **Batteries.** The day each battery will reach `EMPTY_AT`, from the slope of its daily average since
  it was last changed. Batteries report in steps, so a slope needs `MIN_DAYS` days and a real drop.
* **Dropping off.** Devices that lose the network several times a week (`flaky.py`).
* **Fridge.** Electricity use against its own usual (`fridge_trend.py`).
* **Garage opener.** Travel time against last week, and doors that reverse (`garage_health.py`).

`act` means do something this week, `watch` means it is heading the wrong way.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, Iterable

from . import home_health, house_watch
from .atomic import write_text_atomic
from .comfort import daily_means

HISTORY_DAYS = 60
MIN_DAYS = 14
EMPTY_AT = 5.0
JUMP = 15.0
MIN_DROP = 3.0
ACT_DAYS = 14
WATCH_DAYS = 45
LOW_NOW = 15.0
NOTE_WEEKDAY = 6
NOTE_HOUR = 9
# These charge themselves or are charged every day.
CHARGED = re.compile(r"iphone|ipad|phone|watch|tablet|dashboard|macbook|laptop|vacuum|roborock|volvo|car|powerwall|airpods", re.I)


def battery_sensors(states: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        entity for entity in states
        if home_health._domain(entity) == "sensor" and home_health._device_class(entity) == "battery"
        and home_health._number(entity.get("state")) is not None and not house_watch._is_car(entity)
        and not CHARGED.search(f"{entity.get('entity_id')} {home_health._name(entity)}")
    ]


def days_left(means: dict[date, float]) -> tuple[int | None, list[float]]:
    """(days until empty, the daily levels since the battery was last changed)."""
    ordered = sorted(means.items())
    start = 0
    for index in range(1, len(ordered)):
        if ordered[index][1] - ordered[index - 1][1] >= JUMP:
            start = index
    run = ordered[start:]
    levels = [round(value, 1) for _, value in run]
    if len(run) < MIN_DAYS or levels[0] - levels[-1] < MIN_DROP:
        return None, levels
    xs = [(day - run[0][0]).days for day, _ in run]
    mean_x, mean_y = sum(xs) / len(xs), sum(levels) / len(levels)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, levels)) / sum((x - mean_x) ** 2 for x in xs)
    if slope >= -0.02:
        return None, levels
    return max(0, round((levels[-1] - EMPTY_AT) / -slope)), levels


def _thin(values: list[float], points: int = 20) -> list[float]:
    if len(values) <= points:
        return values
    step = (len(values) - 1) / (points - 1)
    return [values[round(index * step)] for index in range(points)]


def _battery_name(entity: dict[str, Any]) -> str:
    return re.sub(r"\s+battery( level)?$", "", home_health._name(entity), flags=re.I)


def items(
    states: list[dict[str, Any]], battery_stats: dict[str, list[dict[str, Any]]], dropouts: list[dict[str, Any]],
    fridge: dict[str, Any] | None, garage: dict[str, Any] | None, zone: tzinfo, today: date,
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

    def add(item_id: str, kind: str, status: str, name: str, headline: str, advice: str, trend: list[float] | None = None, entity_id: str | None = None) -> None:
        found.append({"id": item_id, "kind": kind, "status": status, "name": name, "headline": headline, "advice": advice, "trend": _thin(trend or []), "entityId": entity_id})

    for entity in battery_sensors(states):
        entity_id, level = str(entity["entity_id"]), home_health._number(entity.get("state")) or 0.0
        left, levels = days_left(daily_means(battery_stats.get(entity_id, []), zone))
        status = "act" if level <= LOW_NOW or (left is not None and left <= ACT_DAYS) else "watch" if left is not None and left <= WATCH_DAYS else None
        if status is None:
            continue
        when = f", empty around {(today + timedelta(days=left)).strftime('%b')} {(today + timedelta(days=left)).day}" if left is not None else ""
        add(f"battery-{entity_id}", "battery", status, _battery_name(entity), f"{level:.0f}% left{when}",
            "Change the battery this week." if status == "act" else "Have a spare battery ready.", levels, entity_id)

    # One device drops with all its settings ("Dyson", "Dyson Night Mode"): show it once, by its own name.
    known = [home_health._name(entity) for entity in states]
    seen: set[tuple[str, ...]] = set()
    for device in dropouts:
        key = tuple(str(device["name"]).split()[:2])
        if device.get("kind") != "device" or key in seen:
            continue
        seen.add(key)
        family = [name for name in known if tuple(name.split()[:2]) == key]
        shown = min(family, key=len, default=str(device["name"]))
        hour = device.get("usualHour")
        often = f", mostly around {hour % 12 or 12} {'am' if hour < 12 else 'pm'}" if hour is not None else ""
        add(f"drop-{device['entityId']}", "network", "act" if device["perDay"] >= 5 else "watch", shown,
            f"Dropped off {device['dropouts']} times in a week{often}",
            "If it switches itself off to sleep, this is normal. Otherwise move it nearer the router or restart it.", None, device["entityId"])

    if fridge and fridge.get("status") in ("watch", "high"):
        add("fridge", "power", "act" if fridge["status"] == "high" else "watch", "Fridge",
            f"Using {round((fridge.get('rise') or 0) * 100)}% more electricity than usual", (fridge.get("advice") or [""])[0],
            [week["kwhPerDay"] for week in fridge.get("weeks", [])], fridge.get("entityId"))
    if garage:
        slow = next((side for side in ("closing", "opening") if (garage.get(side) or {}).get("slowing")), None)
        if slow:
            add("garage", "garage", "watch", "Garage opener", f"{slow.capitalize()} takes {garage[slow]['seconds']:.0f} s, up from {garage[slow]['previous']:.0f} s",
                "Have the springs and rollers looked at.")
        elif (garage.get("reversals") or 0) >= 3:
            add("garage", "garage", "watch", "Garage opener", f"Reversed while closing {garage['reversals']} times this week", "Clean the safety sensors near the floor.")
    order = {"act": 0, "watch": 1}
    return sorted(found, key=lambda item: (order[item["status"]], item["name"]))


def note(found: list[dict[str, Any]]) -> tuple[str, str] | None:
    if not found:
        return None
    act = sum(1 for item in found if item["status"] == "act")
    title = f"{act} thing{'s' if act != 1 else ''} to fix this week" if act else f"{len(found)} thing{'s' if len(found) != 1 else ''} to keep an eye on"
    lines = [f"{item['name']}: {item['headline']}" for item in found[:5]]
    return title, ". ".join(lines) + (f". And {len(found) - 5} more." if len(found) > 5 else ".")


class NoteLog:
    """Which week's note has gone out, so a restart on Sunday does not send it twice."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def due(self, local: datetime) -> bool:
        if local.weekday() != NOTE_WEEKDAY or local.hour < NOTE_HOUR:
            return False
        try:
            return json.loads(self._path.read_text()).get("sent") != local.date().isoformat()
        except (OSError, ValueError, AttributeError):
            return True

    def sent(self, day: date) -> None:
        write_text_atomic(self._path, json.dumps({"sent": day.isoformat()}))

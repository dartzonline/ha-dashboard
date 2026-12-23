"""Rules the panel offers after noticing a pattern. The household says yes or no to each.

Read from about a week of history, and only offered when the same thing happened on several days:

* **Light left on.** Usually on for a few minutes, but left on for `LONG_MIN` or more on at least
  `LONG_DAYS` days: turn it off after a while.
* **Same time every day.** A light used only once or twice a day, switched on (or off) within `CLOCK_SPREAD_MIN` of the same time on at
  least `CLOCK_DAYS` days: do it by itself.
* **Garage open after dark** for 15 minutes on two or more evenings: a phone alert.

A suggestion is an ordinary rule, so it goes through `rules.validate_rule`, which refuses to unlock a
door or open a garage. Nothing is offered for a device that a rule already switches, for holiday and
Hatch lights, or once the household has said no (kept in `rule-suggestions.json`).
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any, Iterable

from . import home_health, house_watch, rules
from .atomic import write_text_atomic

LONG_MIN = 45
LONG_DAYS = 3
SHORT_MEDIAN_MIN = 20
CLOCK_DAYS = 5
CLOCK_SPREAD_MIN = 12
CLOCK_MAX_PER_DAY = 2.0
GARAGE_OPEN_MIN = 15
MAX_SHOWN = 4
Point = tuple[float, str]
Session = tuple[float, float]


def watched(states: Iterable[dict[str, Any]]) -> list[str]:
    """Lights worth learning from, and the garage door."""
    picked = []
    for entity in states:
        domain = home_health._domain(entity)
        if entity.get("state") in home_health.DEAD_STATES:
            continue
        if domain == "light" and not house_watch.is_group(entity) and not house_watch.is_exempt_light(entity):
            picked.append(str(entity["entity_id"]))
        elif domain == "cover" and rules.is_garage_like(str(entity["entity_id"]), entity):
            picked.append(str(entity["entity_id"]))
    return picked


def sessions(points: Iterable[Point], on: tuple[str, ...], now: float) -> list[Session]:
    """(start, end) of each time it was on. One that was already on when history begins is dropped."""
    found: list[Session] = []
    start: float | None = None
    seen_off = False
    for moment, state in sorted(points):
        if state in home_health.DEAD_STATES:
            continue
        if state in on:
            if start is None and seen_off:
                start = moment
        else:
            seen_off = True
            if start is not None:
                found.append((start, moment))
                start = None
    if start is not None:
        found.append((start, now))
    return found


def _clock_pattern(moments: list[float], zone: tzinfo) -> tuple[int, int] | None:
    """(minute of the day, days) when most days have one switch within a few minutes of the same time."""
    # A light used all day has a switch near any time you pick, which is chance and not a habit.
    if not moments or len(moments) / len({datetime.fromtimestamp(moment, zone).date() for moment in moments}) > CLOCK_MAX_PER_DAY:
        return None
    by_minute = sorted(((local := datetime.fromtimestamp(moment, zone)).hour * 60 + local.minute, local.date()) for moment in moments)
    best: tuple[int, int] | None = None
    for index, (first, _) in enumerate(by_minute):
        window = [(minute, day) for minute, day in by_minute[index:] if minute - first <= 2 * CLOCK_SPREAD_MIN]
        days = len({day for _, day in window})
        if days >= CLOCK_DAYS and (best is None or days > best[1]):
            best = (int(statistics.median(minute for minute, _ in window)), days)
    return best


def _clock(minute: int) -> str:
    return f"{minute // 60 % 12 or 12}:{minute % 60:02d} {'am' if minute < 720 else 'pm'}"


def _switched_by_rules(existing: list[dict[str, Any]]) -> set[tuple[str, str]]:
    return {(action["entityId"], action["service"]) for rule in existing for action in rule.get("actions", []) if action.get("type") == "service"}


def find(
    history: dict[str, list[Point]], states: list[dict[str, Any]], existing: list[dict[str, Any]],
    dismissed: set[str], zone: tzinfo, now: float,
) -> list[dict[str, Any]]:
    by_id = {str(entity.get("entity_id")): entity for entity in states}
    taken = _switched_by_rules(existing)
    templates = {rule.get("template") for rule in existing}
    found: list[tuple[int, dict[str, Any]]] = []

    def offer(suggestion_id: str, strength: int, title: str, because: str, raw: dict[str, Any]) -> None:
        if suggestion_id in dismissed:
            return
        try:
            rule = rules.validate_rule({**raw, "enabled": True, "template": suggestion_id[:40]})
        except rules.RuleError:
            return
        rule.pop("id")
        found.append((strength, {"id": suggestion_id, "title": title, "because": because, "rule": rule}))

    for entity_id, points in history.items():
        entity = by_id.get(entity_id)
        if entity is None:
            continue
        name = home_health._name(entity).strip()
        if entity_id.startswith("light."):
            runs = sessions(points, ("on",), now)
            lasted = [(end - start) / 60 for start, end in runs]
            long_days = {datetime.fromtimestamp(start, zone).date() for start, end in runs if (end - start) / 60 >= LONG_MIN}
            if (entity_id, "turn_off") not in taken and len(long_days) >= LONG_DAYS and len(lasted) >= 6 and statistics.median(lasted) <= SHORT_MEDIAN_MIN:
                minutes = 10 if statistics.median(lasted) <= 5 else 30
                offer(f"off-{entity_id}", len(long_days) + 3, f"Turn off {name} after {minutes} minutes",
                      f"It's usually on for about {max(1, round(statistics.median(lasted)))} min, but was left on for over {LONG_MIN} min on {len(long_days)} days this week.",
                      {"name": f"{name} off after {minutes} min"[:60], "trigger": {"type": "state", "entityId": entity_id, "to": "on", "forMinutes": minutes},
                       "actions": [{"type": "service", "entityId": entity_id, "service": "turn_off"}]})
                continue
            for service, moments, word in (("turn_on", [start for start, _ in runs], "on"), ("turn_off", [end for _, end in runs if end < now], "off")):
                pattern = _clock_pattern(moments, zone)
                if pattern is None or (entity_id, service) in taken:
                    continue
                minute, days = pattern
                # Coming on by itself without going off again would only make a new light left on.
                stays = round(statistics.median(lasted))
                actions: list[dict[str, Any]] = [{"type": "service", "entityId": entity_id, "service": service}]
                if service == "turn_on":
                    if not 2 <= stays <= 240:
                        continue
                    actions += [{"type": "wait", "minutes": stays}, {"type": "service", "entityId": entity_id, "service": "turn_off"}]
                offer(f"{word}-at-{entity_id}", days, f"Turn {word} {name} at {_clock(minute)}{f' for {stays} minutes' if service == 'turn_on' else ''}", f"It went {word} around then on {days} of the last 8 days.",
                      {"name": f"{name} {word} at {_clock(minute)}"[:60], "trigger": {"type": "time", "at": f"{minute // 60:02d}:{minute % 60:02d}"},
                       "actions": actions})
        elif "garage-after-dark" not in templates:
            late = {datetime.fromtimestamp(start, zone).date() for start, end in sessions(points, ("open", "opening", "closing"), now)
                    if (end - start) / 60 >= GARAGE_OPEN_MIN and (datetime.fromtimestamp(end, zone).hour >= 20 or datetime.fromtimestamp(end, zone).hour < 5)}
            if len(late) >= 2:
                offer(f"garage-{entity_id}", len(late) + 5, "Tell me when the garage stays open after dark", f"It was open for over {GARAGE_OPEN_MIN} min on {len(late)} evenings this week.",
                      {"name": "Garage open after dark", "trigger": {"type": "state", "entityId": entity_id, "to": "open", "forMinutes": GARAGE_OPEN_MIN},
                       "conditions": [{"type": "sun", "sun": "down"}], "actions": [{"type": "notify", "message": f"The garage has been open for {GARAGE_OPEN_MIN} minutes."}]})
    found.sort(key=lambda item: (-item[0], item[1]["title"]))
    return [item for _, item in found[:MAX_SHOWN]]


class Dismissed:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> set[str]:
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            return set()
        return {item for item in data.get("dismissed", []) if isinstance(item, str)} if isinstance(data, dict) else set()

    def add(self, suggestion_id: str) -> None:
        write_text_atomic(self._path, json.dumps({"dismissed": sorted(self.load() | {suggestion_id})}))

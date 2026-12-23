"""Room comfort: how far each room drifts from the thermostat over weeks, and whether a fix worked.

`room_balance.py` says how a room differs this week and at what time of day. This adds the longer
view from daily statistics (kept for months), and a small log of what the household changed, such as
opening a vent. Each change is judged by the room's average gap in the week before against the days
since, once there are `MIN_AFTER_DAYS` full days. The weather moves too, so a gap has to shrink or
grow by `MATTERS` degrees before it is called better or worse.

A sensor whose daily average is exactly the same for `FROZEN_DAYS` days has stopped reporting; real rooms
never do that. Those days are left out, for a room and for the thermostat everything is compared with.
"""

from __future__ import annotations

import json
import statistics
import uuid
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, Iterable

from .atomic import write_text_atomic

DAYS = 28
BEFORE_DAYS = 7
MIN_BEFORE_DAYS = 3
MIN_AFTER_DAYS = 2
MATTERS = 0.7
KEEP = 60
FROZEN_DAYS = 3
OFF = 2.0
RECENT_DAYS = 7
ACTIONS = {
    "vent_open": "Opened the vent", "vent_close": "Closed the vent a little", "blinds": "Changed the blinds",
    "door": "Kept the door open", "schedule": "Changed the thermostat", "seal": "Sealed a draught",
}


def daily_means(rows: Iterable[dict[str, Any]], zone: tzinfo) -> dict[date, float]:
    found = {}
    for row in rows:
        start, mean = row.get("start"), row.get("mean")
        if isinstance(start, (int, float)) and isinstance(mean, (int, float)):
            found[datetime.fromtimestamp(start / 1000, zone).date()] = float(mean)
    return found


def without_frozen(means: dict[date, float]) -> tuple[dict[date, float], date | None]:
    """The days the sensor was really reporting, and the day it froze if it is frozen still."""
    days = sorted(means)
    kept = dict(means)
    frozen_since = None
    start = 0
    for index in range(1, len(days) + 1):
        if index < len(days) and round(means[days[index]], 3) == round(means[days[start]], 3):
            continue
        if index - start >= FROZEN_DAYS:
            for day in days[start:index]:
                del kept[day]
            if index == len(days):
                frozen_since = days[start]
        start = index
    return kept, frozen_since


def daily_gaps(room: dict[date, float], reference: dict[date, float], today: date, days: int = DAYS) -> list[dict[str, Any]]:
    """One entry per day, oldest first; `gap` is None on a day either sensor missed."""
    result = []
    for back in range(days, 0, -1):
        day = today - timedelta(days=back)
        gap = round(room[day] - reference[day], 1) if day in room and day in reference else None
        result.append({"date": day.isoformat(), "gap": gap})
    return result


def judge(gaps: list[dict[str, Any]], changed_on: date) -> dict[str, Any]:
    before = [abs(item["gap"]) for item in gaps if item["gap"] is not None and changed_on - timedelta(days=BEFORE_DAYS) <= date.fromisoformat(item["date"]) < changed_on]
    after = [abs(item["gap"]) for item in gaps if item["gap"] is not None and date.fromisoformat(item["date"]) > changed_on]
    if len(before) < MIN_BEFORE_DAYS or len(after) < MIN_AFTER_DAYS:
        return {"verdict": "waiting", "before": None, "after": None}
    was, now = round(statistics.mean(before), 1), round(statistics.mean(after), 1)
    return {"verdict": "better" if was - now >= MATTERS else "worse" if now - was >= MATTERS else "same", "before": was, "after": now}


class ChangeLog:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            return []
        rows = data.get("changes") if isinstance(data, dict) else None
        return [row for row in rows if isinstance(row, dict) and row.get("action") in ACTIONS and "date" in row] if isinstance(rows, list) else []

    def _save(self, rows: list[dict[str, Any]]) -> None:
        write_text_atomic(self._path, json.dumps({"changes": rows[-KEEP:]}))

    def add(self, entity_id: str, action: str, day: date) -> dict[str, Any]:
        row = {"id": uuid.uuid4().hex[:10], "entityId": entity_id, "action": action, "date": day.isoformat()}
        self._save([*self.load(), row])
        return row

    def remove(self, change_id: str) -> bool:
        rows = self.load()
        kept = [row for row in rows if row["id"] != change_id]
        if len(kept) != len(rows):
            self._save(kept)
        return len(kept) != len(rows)


def report(balance: dict[str, Any], stats: dict[str, list[dict[str, Any]]], changes: list[dict[str, Any]], zone: tzinfo, today: date) -> dict[str, Any]:
    """`room_balance`'s report with four weeks of daily gaps and the household's changes on each room."""
    reference_id = (balance.get("reference") or {}).get("entityId")
    cleaned = {entity_id: without_frozen(daily_means(rows, zone)) for entity_id, rows in stats.items()}
    means = {entity_id: days for entity_id, (days, _) in cleaned.items()}
    frozen = {entity_id: since.isoformat() for entity_id, (_, since) in cleaned.items() if since}
    if reference_id in means:
        reference = means[reference_id]
    else:
        every = {day for days in means.values() for day in days}
        reference = {day: statistics.median(days[day] for days in means.values() if day in days) for day in every}
    rooms = []
    for room in balance.get("rooms", []):
        gaps = daily_gaps(means.get(room["entityId"], {}), reference, today)
        mine = [{**row, "label": ACTIONS[row["action"]], **judge(gaps, date.fromisoformat(row["date"]))} for row in changes if row["entityId"] == room["entityId"]]
        entry = {**room, "daily": gaps, "changes": mine[::-1][:3], "frozenSince": frozen.get(room["entityId"])}
        if reference_id in frozen or room["entityId"] in frozen:
            # This week's comparison has a frozen side: use the last days both really reported.
            real = [item["gap"] for item in gaps if item["gap"] is not None][-RECENT_DAYS:]
            offset = round(statistics.mean(real), 1) if real else None
            status = "stale" if room["entityId"] in frozen or offset is None else "warm" if offset >= OFF else "cool" if offset <= -OFF else "balanced"
            entry.update(offset=offset, parts={}, worstPart=None, status=status,
                         advice="Its sensor has stopped reporting. Check its battery or hub." if room["entityId"] in frozen else "From the last days the thermostat was reporting.")
        rooms.append(entry)
    rooms.sort(key=lambda room: (room.get("status") == "stale", -abs(room.get("offset") or 0)))
    live = [room["offset"] for room in rooms if room.get("status") != "stale" and room.get("offset") is not None]
    return {**balance, "referenceFrozenSince": frozen.get(reference_id or ""), "spread": round(max(live) - min(live), 1) if len(live) >= 2 else None, "rooms": rooms, "actions": [{"id": key, "label": label} for key, label in ACTIONS.items()]}

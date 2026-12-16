"""The house log: a lasting, searchable record of what happened at home.

Home Assistant's own history only goes back about ten days here and is awkward to search. This
listens to the event stream and writes one line per meaningful change -- a door opening, a lock
turning, a light going on -- to a daily file `log/YYYY-MM-DD.jsonl`, kept for 90 days.

Only state changes count (attribute-only updates are skipped), and only for domains a person
would ask about. Sensors, router-seen devices and anything flapping through "unavailable" are
left out.

A line is `{"t": epoch, "e": entity_id, "n": name, "k": kind, "f": from, "s": to}`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterator

from fastapi import APIRouter, HTTPException

from .storage import data_file

logger = logging.getLogger(__name__)

KEEP_DAYS = 90
MAX_LIMIT = 1000
SKIP_STATES = {"unavailable", "unknown", "", None}

BINARY_KINDS = {
    "door": "door", "window": "door", "garage_door": "door", "opening": "door",
    "motion": "motion", "moisture": "water",
}
DOMAIN_KINDS = {
    "lock": "lock", "cover": "door", "light": "light", "switch": "switch", "climate": "climate",
    "media_player": "media", "person": "presence", "device_tracker": "presence", "vacuum": "vacuum",
    "alarm_control_panel": "alarm",
}
# What the filter chips on the page mean.
FILTERS: dict[str, set[str]] = {
    "doors": {"door"},
    "locks": {"lock"},
    "lights": {"light", "switch"},
    "motion": {"motion"},
    "people": {"presence"},
}
MEDIA_OFF = {"off", "standby"}
# Halfway states: "Garage opening" then "Garage open" a few seconds later says the same thing twice.
TRANSITIONAL = {"opening", "closing", "locking", "unlocking"}
# The Hatch schedule blinks its clock every minute at night; the log would be nothing else.
_HATCH_LIGHT = re.compile(r"^light\.\w*hatch\w*_(night_light|clock_display)$")


def kind_of(entity_id: str, state: dict[str, Any]) -> str | None:
    domain = entity_id.partition(".")[0]
    attributes = state.get("attributes") or {}
    if domain == "binary_sensor":
        return BINARY_KINDS.get(str(attributes.get("device_class") or ""))
    if domain == "device_tracker":
        # Household phones report GPS; the hundred-odd router-seen gadgets do not.
        return "presence" if attributes.get("source_type") == "gps" else None
    return DOMAIN_KINDS.get(domain)


def _normal(kind: str, state: str) -> str:
    if kind == "media":
        return "off" if state in MEDIA_OFF else "on"
    return state


def entry_for(event_data: dict[str, Any], moment: float) -> dict[str, Any] | None:
    """The log line for one `state_changed` event, or None when it is not worth keeping."""
    entity_id = event_data.get("entity_id")
    old, new = event_data.get("old_state"), event_data.get("new_state")
    if not isinstance(entity_id, str) or not isinstance(old, dict) or not isinstance(new, dict):
        return None
    before, after = old.get("state"), new.get("state")
    if before == after or before in SKIP_STATES or after in SKIP_STATES or after in TRANSITIONAL:
        return None
    kind = kind_of(entity_id, new)
    if kind is None or _HATCH_LIGHT.match(entity_id):
        return None
    before, after = _normal(kind, str(before)), _normal(kind, str(after))
    if before == after:
        return None
    name = (new.get("attributes") or {}).get("friendly_name") or entity_id
    return {"t": round(moment, 1), "e": entity_id, "n": str(name), "k": kind, "f": before, "s": after}


_WORDS: dict[str, dict[str, str]] = {
    "door": {"on": "opened", "off": "closed", "open": "opened", "closed": "closed", "opening": "opening", "closing": "closing"},
    "motion": {"on": "saw motion", "off": "went still"},
    "water": {"on": "detected water", "off": "is dry again"},
    "lock": {"locked": "locked", "unlocked": "unlocked", "jammed": "jammed", "locking": "locking", "unlocking": "unlocking"},
    "light": {"on": "turned on", "off": "turned off"},
    "switch": {"on": "turned on", "off": "turned off"},
    "media": {"on": "turned on", "off": "turned off"},
    "presence": {"home": "came home", "not_home": "left home"},
    "vacuum": {"cleaning": "started cleaning", "docked": "docked", "returning": "is heading back", "paused": "paused", "idle": "stopped", "error": "has a problem"},
    "alarm": {"disarmed": "disarmed", "armed_home": "armed (home)", "armed_away": "armed (away)", "armed_night": "armed (night)", "triggered": "went off", "arming": "arming", "pending": "pending"},
}


def sentence(entry: dict[str, Any]) -> str:
    """'Patio door opened', 'Thermostat set to heat'."""
    kind, state, name = entry["k"], entry["s"], entry["n"]
    if kind == "climate":
        return f"{name} turned off" if state == "off" else f"{name} set to {state.replace('_', ' ')}"
    word = _WORDS.get(kind, {}).get(state)
    if word is None:
        if kind == "presence":
            return f"{name} arrived at {state.replace('_', ' ')}"
        return f"{name} changed to {state.replace('_', ' ')}"
    return f"{name} {word}"


class HouseLog:
    def __init__(self, directory: Path, get_zone: Callable[[], tzinfo | None] = lambda: None) -> None:
        self.directory = Path(directory)
        self._get_zone = get_zone
        self._pruned_on: date | None = None

    def _day_of(self, moment: float) -> date:
        return datetime.fromtimestamp(moment, self._get_zone()).date()

    def path_for(self, day: date) -> Path:
        return self.directory / f"{day.isoformat()}.jsonl"

    def write(self, entry: dict[str, Any]) -> None:
        day = self._day_of(entry["t"])
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with self.path_for(day).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, separators=(",", ":"), ensure_ascii=False) + "\n")
        except OSError as error:
            logger.warning("Could not write the house log: %s", error)
            return
        if self._pruned_on != day:
            self.prune(day)

    def record(self, event_data: dict[str, Any], moment: float | None = None) -> dict[str, Any] | None:
        entry = entry_for(event_data, moment if moment is not None else time.time())
        if entry is not None:
            self.write(entry)
        return entry

    def prune(self, today: date | None = None) -> list[str]:
        today = today or self._day_of(time.time())
        self._pruned_on = today
        cutoff = today - timedelta(days=KEEP_DAYS)
        removed: list[str] = []
        for day, path in self._files():
            if day < cutoff:
                try:
                    path.unlink()
                    removed.append(path.name)
                except OSError:
                    pass
        return removed

    def _files(self) -> list[tuple[date, Path]]:
        found = []
        try:
            for path in self.directory.glob("*.jsonl"):
                try:
                    found.append((date.fromisoformat(path.stem), path))
                except ValueError:
                    continue
        except OSError:
            return []
        return sorted(found)

    def days(self) -> list[str]:
        return [day.isoformat() for day, _ in reversed(self._files())]

    def _read(self, path: Path) -> list[dict[str, Any]]:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue  # a line torn by a power cut
            if isinstance(row, dict) and {"t", "e", "k", "s"} <= row.keys():
                rows.append(row)
        return rows

    def _newest_first(self, day: date | None) -> Iterator[dict[str, Any]]:
        paths = [self.path_for(day)] if day is not None else [path for _, path in reversed(self._files())]
        for path in paths:
            yield from reversed(self._read(path))

    def query(
        self, day: date | None = None, entity_id: str | None = None, domain: str | None = None,
        kinds: set[str] | None = None, text: str | None = None, state: str | None = None, limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Newest first. With no day, searches back through every kept day until `limit`."""
        needle = (text or "").strip().lower()
        limit = max(1, min(limit, MAX_LIMIT))
        found: list[dict[str, Any]] = []
        for row in self._newest_first(day):
            if entity_id and row["e"] != entity_id:
                continue
            if domain and not row["e"].startswith(f"{domain}."):
                continue
            if kinds and row["k"] not in kinds:
                continue
            if state and row["s"] != state:
                continue
            if needle and needle not in str(row.get("n", "")).lower() and needle not in row["e"].lower() and needle not in sentence(row).lower():
                continue
            found.append(row)
            if len(found) >= limit:
                break
        return found

    def last(self, entity_id: str, state: str | None = None) -> dict[str, Any] | None:
        """The most recent logged change for `entity_id` (optionally: to `state`)."""
        rows = self.query(entity_id=entity_id, state=state, limit=1)
        return rows[0] if rows else None


def public(entry: dict[str, Any], zone: tzinfo | None = None) -> dict[str, Any]:
    return {
        "at": datetime.fromtimestamp(entry["t"], zone).isoformat(), "entityId": entry["e"],
        "name": entry.get("n") or entry["e"], "kind": entry["k"], "from": entry.get("f"), "to": entry["s"],
        "text": sentence(entry),
    }


async def run(bridge: Any, house_log: HouseLog) -> None:
    """Background task: write every meaningful change from the event bridge to the log."""
    queue = bridge.subscribe()
    try:
        house_log.prune()
        while True:
            message = await queue.get()
            if message.get("type") != "event":
                continue
            event = message.get("event") or {}
            if event.get("event_type", "state_changed") != "state_changed":
                continue
            try:
                house_log.record(event.get("data") or {})
            except Exception as error:  # noqa: BLE001 - one odd event must not stop the log
                logger.debug("House log skipped an event: %s", error)
    finally:
        bridge.unsubscribe(queue)


# --- API ----------------------------------------------------------------------------------------

_zone: tzinfo | None = None
_default: HouseLog | None = None


def default() -> HouseLog:
    global _default
    if _default is None:
        _default = HouseLog(data_file("log"), lambda: _zone)
    return _default


async def start(bridge: Any, get_zone: Callable[[], Awaitable[tzinfo]]) -> None:
    """Learn the household's time zone (for day boundaries), then run the log. One line in lifespan."""
    global _zone
    try:
        _zone = await get_zone()
    except Exception as error:  # noqa: BLE001 - fall back to the server's zone
        logger.debug("House log is using the server's time zone: %s", error)
    await run(bridge, default())


router = APIRouter(prefix="/api/log", tags=["house log"])


def _parse_day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise HTTPException(400, "Day must look like 2026-12-15") from error


@router.get("")
def query_log(
    day: str | None = None, entity: str | None = None, domain: str | None = None, filter: str | None = None,
    q: str | None = None, limit: int = 300,
) -> dict[str, Any]:
    """`day` defaults to today unless an entity or search is given, which then looks back through every kept day."""
    log = default()
    chosen = _parse_day(day)
    if chosen is None and not entity and not q:
        chosen = datetime.now(_zone).date()
    kinds = FILTERS.get(filter or "")
    rows = log.query(chosen, entity, domain, kinds, q, None, limit)
    return {
        "day": chosen.isoformat() if chosen else None,
        "events": [public(row, _zone) for row in rows],
        "days": log.days(),
        "filters": sorted(FILTERS),
    }


@router.get("/last")
def last_time(entity: str, state: str | None = None) -> dict[str, Any]:
    """'When did the patio door last open?' -> /api/log/last?entity=binary_sensor.patio_door&state=on"""
    row = default().last(entity, state)
    return {"event": public(row, _zone) if row else None}

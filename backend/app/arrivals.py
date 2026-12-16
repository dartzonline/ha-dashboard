"""Arrivals and departures: who came home, who left, and when the house emptied.

Read once a minute from the household phones chosen in the mode settings (`modes.phone_is_home`)
and the garage door. A phone dropping off the Wi-Fi for a minute or two is common, so a phone only
counts as gone after `GONE_AFTER_S` away; it counts as back the minute it is seen again.

Events kept (newest first, at most `KEEP_EVENTS`, in `presence.json`):

* `arrived` / `left`: one phone.
* `first_home`: the first phone back after everyone had left.
* `everyone_left`: the last phone has gone. The rules engine sends the departure check from this.
* `garage_opened` / `garage_closed`: the garage door, so an arrival can be read next to it.

Nothing fires on the first look after a start, so a restart never reports an arrival.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any

from . import house_watch, modes
from .atomic import write_text_atomic

logger = logging.getLogger(__name__)

GONE_AFTER_S = 10 * 60.0
KEEP_EVENTS = 60
_MAC_PREFIX = "mac:"


def clock_text(moment: float, zone: tzinfo | None) -> str:
    """5:42 pm."""
    local = datetime.fromtimestamp(moment, zone)
    return f"{local.hour % 12 or 12}:{local.minute:02d} {'am' if local.hour < 12 else 'pm'}"


def phone_name(entry: str, states: list[dict[str, Any]]) -> str | None:
    """A person-readable name for a household phone entry, when one can be found."""
    if entry.startswith("name:"):
        return entry[5:].strip() or None
    mac = entry[len(_MAC_PREFIX):] if entry.startswith(_MAC_PREFIX) else None
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        if not entity_id.startswith("device_tracker."):
            continue
        attributes = entity.get("attributes") or {}
        if entity_id == entry or (mac and str(attributes.get("mac") or "").lower().replace("-", ":") == mac):
            name = attributes.get("friendly_name") or attributes.get("host_name")
            return str(name) if name else entity_id.split(".", 1)[1].replace("_", " ")
    return None


def _is_garage_door(entity: dict[str, Any]) -> bool:
    if not str(entity.get("entity_id", "")).startswith("cover."):
        return False
    attributes = entity.get("attributes") or {}
    return attributes.get("device_class") == "garage" or house_watch._mentions(entity, house_watch.GARAGE_TERMS)


class Presence:
    def __init__(self, store_path: Path | None) -> None:
        self._path = store_path
        self.events: list[dict[str, Any]] = self._load()
        self._present: dict[str, bool] = {}
        self._away_since: dict[str, float] = {}
        self._names: dict[str, str] = {}
        self._garage: dict[str, str] = {}
        self.phones: tuple[str, ...] = ()

    def _load(self) -> list[dict[str, Any]]:
        if self._path is None:
            return []
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            return []
        events = data.get("events") if isinstance(data, dict) else None
        return [event for event in events if isinstance(event, dict)][:KEEP_EVENTS] if isinstance(events, list) else []

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            write_text_atomic(self._path, json.dumps({"events": self.events}))
        except OSError:
            logger.warning("Could not save the arrivals history", exc_info=True)

    def name(self, phone: str) -> str:
        return self._names.get(phone) or (phone[5:] if phone.startswith("name:") else "A phone")

    def observe(self, states: list[dict[str, Any]], phones: tuple[str, ...], moment: float, zone: tzinfo | None) -> list[dict[str, Any]]:
        """Look at the phones and the garage once; returns the events that just happened (oldest first)."""
        self.phones = phones
        new: list[dict[str, Any]] = []
        known = [phone for phone in phones if phone in self._present]
        anyone_before = any(self._present[phone] for phone in known)
        for phone in phones:
            found = phone_name(phone, states)
            if found:
                self._names[phone] = found
            home = modes.phone_is_home(phone, states)
            if phone not in self._present:
                self._present[phone] = home
                if not home:
                    self._away_since[phone] = moment
                continue
            if home:
                self._away_since.pop(phone, None)
                if not self._present[phone]:
                    self._present[phone] = True
                    new.append(self._event("arrived", moment, zone, who=self.name(phone)))
            else:
                since = self._away_since.setdefault(phone, moment)
                if self._present[phone] and moment - since >= GONE_AFTER_S:
                    self._present[phone] = False
                    new.append(self._event("left", since, zone, who=self.name(phone)))
        for gone in [phone for phone in self._present if phone not in phones]:
            self._present.pop(gone, None)
            self._away_since.pop(gone, None)
        # Only phones seen before count, so adding a phone in Settings is not an arrival.
        anyone_now = any(self._present.get(phone) for phone in known)
        if known and not any(self._present.get(phone) for phone in phones if phone not in known):
            if anyone_before and not anyone_now:
                last_left = max((self._away_since.get(phone, moment) for phone in known), default=moment)
                new.append(self._event("everyone_left", last_left, zone))
            elif not anyone_before and anyone_now:
                first = next((event for event in new if event["kind"] == "arrived"), None)
                new.append(self._event("first_home", moment, zone, who=first.get("who") if first else None))
        for entity in states:
            if not _is_garage_door(entity):
                continue
            entity_id = str(entity["entity_id"])
            state = str(entity.get("state"))
            before = self._garage.get(entity_id)
            self._garage[entity_id] = state
            if before is not None and before != state and state in ("open", "closed") and before in ("open", "closed", "opening", "closing"):
                new.append(self._event("garage_opened" if state == "open" else "garage_closed", moment, zone))
        if new:
            self.events = (list(reversed(new)) + self.events)[:KEEP_EVENTS]
            self._save()
        return new

    @staticmethod
    def _event(kind: str, at: float, zone: tzinfo | None, who: str | None = None) -> dict[str, Any]:
        when = clock_text(at, zone)
        person = who or "Someone"
        text = {
            "arrived": f"{person} arrived at {when}",
            "left": f"{person} left at {when}",
            "everyone_left": f"Everyone left at {when}",
            "first_home": f"{person} was first home at {when}",
            "garage_opened": f"Garage opened at {when}",
            "garage_closed": f"Garage closed at {when}",
        }[kind]
        return {"at": at, "kind": kind, "who": who, "text": text}

    def status(self) -> dict[str, Any]:
        people = [{"phone": phone, "name": self.name(phone), "home": bool(self._present.get(phone))} for phone in self.phones]
        last_arrival = next((event for event in self.events if event.get("kind") in ("arrived", "first_home")), None)
        last_departure = next((event for event in self.events if event.get("kind") in ("left", "everyone_left")), None)
        return {
            "people": people,
            "anyoneHome": any(person["home"] for person in people),
            "events": self.events[:30],
            "lastArrival": last_arrival,
            "lastDeparture": last_departure,
        }

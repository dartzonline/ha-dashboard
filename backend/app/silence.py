"""Devices that have gone silent while Home Assistant still shows their last state.

When a hub stops talking, its locks keep reading "locked" and its doors "closed" for as long as
nobody looks. "Nothing has changed for a week" is not proof of that (a door nobody uses looks the
same), so a device is only called silent on one of three kinds of evidence:

* **Contradiction.** A lock reads "locked", but the sensor on the same door has moved since the lock
  last reported. A bolted door cannot open, so the lock's reading is old.
* **Silent hub.** Nothing from the whole integration has reported for `HUB_SILENT_S`, and it either
  has a contradiction or at least two sensors that normally report all day (temperature, power...).
* **Unavailable.** Home Assistant itself says it cannot reach the device.

Left out: the car, and dead entities a re-paired device left behind.

A Home Assistant restart stamps every entity with the same moment. Those stamps are not reports, so
`SilenceWatch` keeps a silent device silent through a restart until it really reports again.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Iterable

from . import home_health, house_watch, inbox

logger = logging.getLogger(__name__)

GRACE_S = 10 * 60.0
HUB_SILENT_S = 6 * 3600.0
RESTART_BURST = 12
CONFIRM_S = 10 * 60.0
CHATTY_CLASSES = {"temperature", "humidity", "power", "illuminance", "voltage", "current", "signal_strength", "carbon_dioxide", "pm25"}
KINDS = ("lock", "garage", "door", "leak", "smoke", "motion")
UNSURE_KINDS = ("lock", "garage", "door")
_GENERIC = {"door", "lock", "sensor", "contact", "the", "living", "room", "lawn", "smart", "deadbolt", "opening"}
# Two names for the same way in.
_SAME = {"main": "front", "entry": "front", "entrance": "front", "back": "patio"}

# Doors between rooms: often open, and nothing to do with the house being closed up.
INSIDE_TERMS: tuple[str, ...] = ("pantry", "closet", "media", "bedroom", "bathroom", "office", "laundry")

Entity = dict[str, Any]


def reported_at(entity: Entity) -> float | None:
    """When the device last said anything, even if it only repeated itself."""
    stamps = [home_health._parse_time(entity.get(key)) for key in ("last_reported", "last_updated", "last_changed")]
    return max((stamp for stamp in stamps if stamp is not None), default=None)


def _words(entity: Entity) -> set[str]:
    text = f"{str(entity.get('entity_id', '')).partition('.')[2]} {home_health._name(entity)}".lower()
    return {_SAME.get(word, word) for word in re.split(r"[^a-z]+", text) if word}


def kind_of(entity: Entity) -> str | None:
    domain, klass = home_health._domain(entity), home_health._device_class(entity)
    if domain == "lock":
        return "lock"
    if domain == "cover" and (klass == "garage" or house_watch._mentions(entity, house_watch.GARAGE_TERMS)):
        return "garage"
    if domain != "binary_sensor":
        return None
    if klass in ("door", "window", "opening", "garage_door"):
        return "door"
    return {"moisture": "leak", "smoke": "smoke", "gas": "smoke", "motion": "motion", "occupancy": "motion"}.get(klass)


def is_inside(entity: Entity) -> bool:
    return kind_of(entity) == "door" and house_watch._mentions(entity, INSIDE_TERMS)


def restart_minutes(states: Iterable[Entity]) -> set[int]:
    """Minutes in which many entities were stamped at once: Home Assistant starting, not reports."""
    crowd = Counter(int(stamp // 60) for entity in states if (stamp := home_health._parse_time(entity.get("last_changed"))) is not None)
    return {minute for minute, count in crowd.items() if count >= RESTART_BURST}


def _door_for(lock: Entity, doors: list[Entity]) -> Entity | None:
    """The sensor on the same door as this lock: the only live one sharing a telling word."""
    words = _words(lock) - _GENERIC
    matches = [door for door in doors if words & (_words(door) - _GENERIC)]
    return matches[0] if len(matches) == 1 else None


def _ago(seconds: float) -> str:
    hours = seconds / 3600
    if hours < 1:
        return f"{max(1, round(seconds / 60))} min ago"
    return f"{round(hours)} h ago" if hours < 48 else f"{round(hours / 24)} days ago"


def _replaced(states: list[Entity]) -> set[str]:
    """Unavailable leftovers of a re-paired device: a live entity of the same kind covers the same words."""
    found = {str(item["entityId"]) for item in home_health.duplicate_entities(states)}
    live = [(kind_of(entity), _words(entity)) for entity in states if entity.get("state") not in home_health.DEAD_STATES and kind_of(entity)]
    for entity in states:
        kind = kind_of(entity)
        if kind and entity.get("state") in home_health.DEAD_STATES:
            words = _words(entity)
            if any(other == kind and words <= live_words for other, live_words in live):
                found.add(str(entity["entity_id"]))
    return found


def find(states: Iterable[Entity], origins: dict[str, str], now: float) -> list[dict[str, Any]]:
    """Every watched device that is not reporting. `origins` maps an entity to its integration."""
    states = list(states)
    watched = [entity for entity in states if kind_of(entity) and not house_watch._is_car(entity)]
    leftovers = _replaced(states)
    bursts = restart_minutes(states)
    doors = [entity for entity in watched if kind_of(entity) == "door" and entity.get("state") in ("on", "off") and not house_watch._mentions(entity, house_watch.FRIDGE_TERMS)]
    found: dict[str, dict[str, Any]] = {}

    def add(entity: Entity, reason: str, detail: str) -> None:
        entity_id = str(entity["entity_id"])
        heard = reported_at(entity)
        found.setdefault(entity_id, {
            "entityId": entity_id, "name": home_health._name(entity), "kind": kind_of(entity), "shown": entity.get("state"),
            "reason": reason, "detail": detail,
            "lastHeard": datetime.fromtimestamp(heard, timezone.utc).isoformat() if heard is not None else None,
        })

    contradicted: set[str] = set()
    for lock in watched:
        if kind_of(lock) != "lock" or lock.get("state") != "locked":
            continue
        door = _door_for(lock, doors)
        heard = reported_at(lock)
        moved = home_health._parse_time(door.get("last_changed")) if door else None
        if heard is None or moved is None or int(moved // 60) in bursts or moved - heard <= GRACE_S:
            continue
        contradicted.add(origins.get(str(lock["entity_id"]), ""))
        add(lock, "contradiction", f"{home_health._name(door or {})} opened {_ago(now - moved)}, but the lock never said it was unlocked.")

    groups: dict[str, list[Entity]] = {}
    for entity in states:
        origin = origins.get(str(entity.get("entity_id", "")))
        if origin and entity.get("state") not in home_health.DEAD_STATES:
            groups.setdefault(origin, []).append(entity)
    for origin, members in groups.items():
        newest = max((stamp for entity in members if (stamp := reported_at(entity)) is not None), default=None)
        if newest is None or now - newest < HUB_SILENT_S:
            continue
        chatty = sum(1 for entity in members if home_health._device_class(entity) in CHATTY_CLASSES and home_health._number(entity.get("state")) is not None)
        if origin not in contradicted and chatty < 2:
            continue
        for entity in members:
            if entity in watched:
                add(entity, "hub", f"Nothing from its hub has reported for {_ago(now - newest).removesuffix(' ago')}.")

    for entity in watched:
        if entity.get("state") == "unavailable" and str(entity["entity_id"]) not in leftovers and kind_of(entity) in UNSURE_KINDS:
            add(entity, "unavailable", "Home Assistant can't reach it.")
    return sorted(found.values(), key=lambda item: (KINDS.index(item["kind"]), item["name"]))


def names(items: list[dict[str, Any]], limit: int = 3) -> str:
    shown = [str(item["name"]) for item in items[:limit]]
    extra = len(items) - len(shown)
    if extra:
        shown.append(f"{extra} more")
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}" if shown else ""


class SilenceWatch:
    """Runs once a minute: keeps the list, the inbox item, and the warning when a mode locks up."""

    def __init__(self, notify: Callable[[str, str], Awaitable[Any]] | None = None) -> None:
        self._notify = notify
        self._since: dict[str, float] = {}
        self._known: dict[str, dict[str, Any]] = {}
        self._mode: str | None = None

    def look(self, states: list[Entity], origins: dict[str, str], now: float) -> list[dict[str, Any]]:
        """The list right now, without side effects on the inbox."""
        found = {item["entityId"]: item for item in find(states, origins, now)}
        bursts = restart_minutes(states)
        by_id = {str(entity.get("entity_id")): entity for entity in states}
        for entity_id, item in self._known.items():
            entity = by_id.get(entity_id)
            heard = reported_at(entity) if entity else None
            if entity_id not in found and heard is not None and int(heard // 60) in bursts and item["reason"] != "unavailable":
                found[entity_id] = item  # only a restart's stamp since: still no word from it
            elif entity_id in found and item["reason"] != "unavailable" and heard is not None and int(heard // 60) in bursts:
                found[entity_id] = {**found[entity_id], "lastHeard": item["lastHeard"]}
        return sorted(found.values(), key=lambda item: (KINDS.index(item["kind"]), item["name"]))

    async def tick(self, states: list[Entity], origins: dict[str, str], mode: str, now: float) -> None:
        items = self.look(states, origins, now)
        ids = {item["entityId"] for item in items}
        self._since = {entity_id: self._since.get(entity_id, now) for entity_id in ids}
        self._known = {item["entityId"]: item for item in items}
        settled = [item for item in items if now - self._since[item["entityId"]] >= CONFIRM_S]
        if settled:
            unsure = [item for item in settled if item["kind"] in UNSURE_KINDS]
            title = f"{names(unsure or settled)} not reporting"
            inbox.post("devices", title, "The panel is showing old readings for these. Check them by hand, then reload their hub in Home Assistant.",
                       "warning", settled[0]["entityId"], key="silent", occurrence=",".join(sorted(item["entityId"] for item in settled)))
        elif not items:
            inbox.resolve("silent")
        entered = self._mode is not None and mode != self._mode and mode in ("away", "night", "vacation")
        self._mode = mode
        unsure = [item for item in items if item["kind"] in ("lock", "garage")]
        if entered and unsure:
            title, message = f"Can't confirm: {names(unsure)}", f"{mode.capitalize()} mode started, but the panel has no fresh reading. Check by hand."
            if self._notify is not None:
                try:
                    await self._notify(title, message)
                    return
                except Exception:  # noqa: BLE001 - the inbox still gets it below
                    logger.warning("Could not send the lock check", exc_info=True)
            inbox.post("devices", title, message, "warning", unsure[0]["entityId"], key="silent-mode")

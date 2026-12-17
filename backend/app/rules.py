"""Rules in plain words: "When the pantry door is closed for 2 minutes, turn off the pantry light."

The household writes rules on the panel; the add-on runs them once a minute from `watch_tick`, so
they keep working while every tablet is asleep. Kept in `rules.json` (at most `MAX_RULES`).

A rule has one trigger, optional conditions (all must hold when it fires) and one or more actions.

Triggers are edges, not levels: "door closed" fires when the door *becomes* closed, never because it
already was when the add-on started or when the rule was saved. "For N minutes" fires once, N
minutes after the change, if the state held the whole time. A state that flipped and came back
between two looks still counts (read from Home Assistant's `last_changed`).

Safety:

* A rule can never unlock a lock or open a garage door. The API refuses to save one, and each
  service call is checked again before it is sent.
* A rule fires at most once a minute.
* A rule whose device is gone is shown as broken and skipped; one rule failing never stops the rest.

"Wait N minutes" pauses the rule and runs the remaining actions on a later tick. Waits are saved
with the rules, so a restart keeps them; one that came due while the add-on was down runs on the
first tick back, unless it is more than `STALE_WAIT_S` late, when it is dropped and logged. If the
rule fires again while waiting, the wait starts over.

Arrivals and departures come from `arrivals.Presence`. When everyone has left, the departure check
sends one notification listing what is still unlocked, open or on (`morning_run.left_behind`),
unless an "everyone left" rule already sent a phone alert that minute, so nobody gets two.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, time as clock_time, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import APIRouter, Body, Depends, HTTPException

from . import arrivals, hatch, house_watch, inbox, modes, morning_run, notifier, panel_lock
from .atomic import write_text_atomic

logger = logging.getLogger(__name__)

MAX_RULES = 100
MAX_CONDITIONS = 6
MAX_ACTIONS = 10
MAX_WAIT_MINUTES = 12 * 60
MAX_FOR_MINUTES = 12 * 60
MIN_GAP_S = 60.0
# A clock or sun trigger that just fired won't fire again for this long, however the times jitter.
REPEAT_GUARD_S = 30 * 60.0
# After a longer gap than this between looks (a restart, Home Assistant down), clock and sun
# triggers that were missed are skipped rather than all fired at once.
CATCH_UP_S = 10 * 60.0
STALE_WAIT_S = 60 * 60.0
KEEP_ACTIVITY = 60
KEEP_MESSAGES = 20
MESSAGE_SHOWN_S = 12 * 3600.0

_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_ENTITY = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
DEAD_STATES = {"unavailable", "unknown"}

_ON_OFF = frozenset({"turn_on", "turn_off", "toggle"})
SERVICES: dict[str, frozenset[str]] = {
    "light": _ON_OFF,
    "switch": _ON_OFF,
    "fan": _ON_OFF,
    "input_boolean": _ON_OFF,
    "media_player": _ON_OFF,
    "cover": frozenset({"open_cover", "close_cover"}),
    "lock": frozenset({"lock"}),
}
_GARAGE_WORDS = house_watch.GARAGE_TERMS + ("gate", "ratgdo")

TRIGGER_TYPES = ("state", "time", "sun", "mode", "presence")
CONDITION_TYPES = ("mode", "time", "state", "sun", "open")
ACTION_TYPES = ("service", "mode", "wait", "notify", "panel")
PRESENCE_EVENTS = ("everyone_left", "first_home")

NotifyFn = Callable[[str, str], Awaitable[Any]]
CallService = Callable[[str, str, dict[str, Any]], Awaitable[Any]]


def post_to_inbox(title: str, message: str, key: str) -> None:
    """A rule's "show on the panel" message, into the household inbox."""
    inbox.post("rules", title, message, "info", key=key)


class RuleError(ValueError):
    """A rule that can't be saved, with a reason a person can read."""


# --- checking a rule -----------------------------------------------------------------


def _text(value: Any, field: str, limit: int, required: bool = True) -> str:
    text = value.strip() if isinstance(value, str) else ""
    if required and not text:
        raise RuleError(f"{field} is missing.")
    if len(text) > limit:
        raise RuleError(f"{field} is too long (at most {limit} letters).")
    return text


def _int(value: Any, field: str, low: int, high: int, default: int | None = None) -> int:
    if value is None and default is not None:
        return default
    if type(value) is not int or not low <= value <= high:
        raise RuleError(f"{field} must be a whole number from {low} to {high}.")
    return value


def _clock(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _CLOCK.match(value):
        raise RuleError(f"{field} must be a time like 21:00.")
    return value


def _entity(value: Any, field: str = "Device") -> str:
    if not isinstance(value, str) or not _ENTITY.match(value):
        raise RuleError(f"{field} is missing.")
    return value


def _mode(value: Any) -> str:
    if value not in modes.MODES:
        raise RuleError(f"Unknown home mode: {value}.")
    return str(value)


def is_garage_like(entity_id: str, entity: dict[str, Any] | None = None) -> bool:
    searchable = entity_id.lower()
    if entity:
        attributes = entity.get("attributes") or {}
        if attributes.get("device_class") in ("garage", "gate"):
            return True
        searchable += " " + str(attributes.get("friendly_name") or "").lower()
    return any(word in searchable for word in _GARAGE_WORDS)


def refusal(domain: str, service: str, entity_id: str, entity: dict[str, Any] | None = None) -> str | None:
    """Why a rule may not make this call, or None when it may."""
    if domain == "lock" and service != "lock":
        return "Rules can't unlock doors. They can only lock them."
    if domain == "cover" and service == "open_cover" and is_garage_like(entity_id, entity):
        return "Rules can't open the garage. They can only close it."
    if entity_id.split(".", 1)[0] != domain:
        return "That action doesn't fit that device."
    if domain not in SERVICES or service not in SERVICES[domain]:
        return f"Rules can't do {service.replace('_', ' ')} on that device."
    return None


def _trigger(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("type") not in TRIGGER_TYPES:
        raise RuleError("Pick what starts the rule.")
    kind = raw["type"]
    if kind == "state":
        return {
            "type": kind,
            "entityId": _entity(raw.get("entityId")),
            "to": _text(raw.get("to"), "The state to watch for", 40),
            "forMinutes": _int(raw.get("forMinutes"), "Minutes", 0, MAX_FOR_MINUTES, default=0),
        }
    if kind == "time":
        days = raw.get("weekdays") or []
        if not isinstance(days, list) or any(type(day) is not int or not 0 <= day <= 6 for day in days):
            raise RuleError("Weekdays must be from Monday (0) to Sunday (6).")
        return {"type": kind, "at": _clock(raw.get("at"), "The time"), "weekdays": sorted(set(days))}
    if kind == "sun":
        if raw.get("event") not in ("sunset", "sunrise"):
            raise RuleError("Pick sunset or sunrise.")
        return {"type": kind, "event": raw["event"], "offsetMinutes": _int(raw.get("offsetMinutes"), "Minutes from the sun", -240, 240, default=0)}
    if kind == "mode":
        return {"type": kind, "mode": _mode(raw.get("mode"))}
    if raw.get("event") not in PRESENCE_EVENTS:
        raise RuleError("Pick everyone leaves or first person home.")
    return {"type": kind, "event": raw["event"]}


def _condition(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("type") not in CONDITION_TYPES:
        raise RuleError("One of the conditions isn't complete.")
    kind = raw["type"]
    if kind == "mode":
        chosen = raw.get("modes")
        if not isinstance(chosen, list) or not chosen:
            raise RuleError("Pick at least one home mode.")
        return {"type": kind, "modes": list(dict.fromkeys(_mode(item) for item in chosen))}
    if kind == "time":
        after, before = _clock(raw.get("after"), "From"), _clock(raw.get("before"), "Until")
        if after == before:
            raise RuleError("From and until can't be the same time.")
        return {"type": kind, "after": after, "before": before}
    if kind == "state":
        return {"type": kind, "entityId": _entity(raw.get("entityId")), "state": _text(raw.get("state"), "The state", 40)}
    if kind == "sun":
        if raw.get("sun") not in ("up", "down"):
            raise RuleError("Pick sun up or sun down.")
        return {"type": kind, "sun": raw["sun"]}
    return {"type": kind}


def _action(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("type") not in ACTION_TYPES:
        raise RuleError("One of the actions isn't complete.")
    kind = raw["type"]
    if kind == "service":
        entity_id = _entity(raw.get("entityId"))
        service = raw.get("service")
        if not isinstance(service, str):
            raise RuleError("Pick what to do with the device.")
        reason = refusal(entity_id.split(".", 1)[0], service, entity_id)
        if reason:
            raise RuleError(reason)
        return {"type": kind, "entityId": entity_id, "service": service}
    if kind == "mode":
        return {"type": kind, "mode": _mode(raw.get("mode"))}
    if kind == "wait":
        return {"type": kind, "minutes": _int(raw.get("minutes"), "Minutes to wait", 1, MAX_WAIT_MINUTES)}
    if kind == "notify":
        return {"type": kind, "message": _text(raw.get("message"), "The message", 200), "listOpen": raw.get("listOpen") is True}
    return {"type": kind, "message": _text(raw.get("message"), "The message", 200)}


def validate_rule(raw: Any, rule_id: str | None = None) -> dict[str, Any]:
    """A clean copy of a rule from the panel, or RuleError saying what is wrong."""
    if not isinstance(raw, dict):
        raise RuleError("That isn't a rule.")
    conditions = raw.get("conditions") or []
    actions = raw.get("actions") or []
    if not isinstance(conditions, list) or len(conditions) > MAX_CONDITIONS:
        raise RuleError(f"A rule can have at most {MAX_CONDITIONS} conditions.")
    if not isinstance(actions, list) or not actions:
        raise RuleError("Add at least one action.")
    if len(actions) > MAX_ACTIONS:
        raise RuleError(f"A rule can have at most {MAX_ACTIONS} actions.")
    clean_actions = [_action(item) for item in actions]
    if all(action["type"] == "wait" for action in clean_actions):
        raise RuleError("Add something to do after the wait.")
    template = raw.get("template")
    return {
        "id": rule_id or uuid.uuid4().hex[:12],
        "name": _text(raw.get("name"), "The name", 60),
        "enabled": raw.get("enabled") is True,
        "trigger": _trigger(raw.get("trigger")),
        "conditions": [_condition(item) for item in conditions],
        "actions": clean_actions,
        **({"template": template} if isinstance(template, str) and len(template) <= 40 else {}),
    }


def entities_in(rule: dict[str, Any]) -> list[str]:
    found = [rule["trigger"].get("entityId")] + [item.get("entityId") for item in rule["conditions"] + rule["actions"]]
    return [entity_id for entity_id in dict.fromkeys(found) if entity_id]


# --- templates -----------------------------------------------------------------------

PANTRY_DOOR = "binary_sensor.kitchen_pantry_door_door"
PANTRY_LIGHT = "light.smart_wi_fi_switch_2"
GARAGE_DOOR = "cover.ratgdov25i_8e54c8_door"
FRONT_LOCK = "lock.living_room_front_door"

TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "pantry-light",
        "title": "Pantry light off",
        "description": "Turns the pantry light off 2 minutes after the pantry door closes.",
        "rule": {
            "name": "Pantry light off",
            "trigger": {"type": "state", "entityId": PANTRY_DOOR, "to": "off", "forMinutes": 2},
            "actions": [{"type": "service", "entityId": PANTRY_LIGHT, "service": "turn_off"}],
        },
    },
    {
        "id": "lock-after-garage",
        "title": "Lock up at night",
        "description": "Locks the front door when the garage closes after 9 pm.",
        "rule": {
            "name": "Lock up at night",
            "trigger": {"type": "state", "entityId": GARAGE_DOOR, "to": "closed"},
            "conditions": [{"type": "time", "after": "21:00", "before": "05:00"}],
            "actions": [{"type": "service", "entityId": FRONT_LOCK, "service": "lock"}],
        },
    },
    {
        "id": "welcome-home",
        "title": "Welcome home",
        "description": "Turns on the lights you pick when the first person gets home after dark.",
        "needsLights": True,
        "rule": {
            "name": "Welcome home",
            "trigger": {"type": "presence", "event": "first_home"},
            "conditions": [{"type": "sun", "sun": "down"}],
            "actions": [],
        },
    },
    {
        "id": "everyone-left",
        "title": "Everyone left",
        "description": "Sends a phone alert if a door is unlocked or open after everyone leaves.",
        "rule": {
            "name": "Everyone left",
            "trigger": {"type": "presence", "event": "everyone_left"},
            "conditions": [{"type": "open"}],
            "actions": [{"type": "notify", "message": "Everyone has left and a door is unlocked or open.", "listOpen": True}],
        },
    },
    {
        "id": "garage-after-dark",
        "title": "Garage open after dark",
        "description": "Sends a phone alert when the garage has been open 15 minutes after dark.",
        "rule": {
            "name": "Garage open after dark",
            "trigger": {"type": "state", "entityId": GARAGE_DOOR, "to": "open", "forMinutes": 15},
            "conditions": [{"type": "sun", "sun": "down"}],
            "actions": [{"type": "notify", "message": "The garage has been open for 15 minutes."}],
        },
    },
]


def rule_from_template(template_id: str, entity_ids: list[str] | None = None) -> dict[str, Any]:
    template = next((item for item in TEMPLATES if item["id"] == template_id), None)
    if template is None:
        raise RuleError("That template doesn't exist.")
    raw = json.loads(json.dumps(template["rule"]))
    if template.get("needsLights"):
        lights = [item for item in entity_ids or [] if isinstance(item, str) and item.split(".", 1)[0] in ("light", "switch")]
        if not lights:
            raise RuleError("Pick at least one light.")
        raw["actions"] = [{"type": "service", "entityId": light, "service": "turn_on"} for light in dict.fromkeys(lights)][:MAX_ACTIONS]
    return validate_rule({**raw, "enabled": False, "template": template_id})


# --- reading the house ---------------------------------------------------------------


def _timestamp(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _name(entity: dict[str, Any] | None, entity_id: str) -> str:
    friendly = ((entity or {}).get("attributes") or {}).get("friendly_name")
    return str(friendly) if friendly else entity_id.split(".", 1)[-1].replace("_", " ")


def open_things(states: list[dict[str, Any]]) -> list[str]:
    """Doors, locks and the garage that are unlocked or open (no lights or speakers)."""
    items, _ = morning_run.left_behind(states)
    return [str(item["label"]) for item in items if str(item.get("entityId", "")).split(".", 1)[0] in ("lock", "binary_sensor", "cover")]


_SERVICE_WORDS = {
    "turn_on": "Turned on", "turn_off": "Turned off", "toggle": "Switched",
    "open_cover": "Opened", "close_cover": "Closed", "lock": "Locked",
}


@dataclass
class Pending:
    run_at: float
    actions: list[dict[str, Any]]


class RuleEngine:
    def __init__(
        self,
        store_path: Path,
        call_service: CallService,
        notify: NotifyFn,
        set_mode: Callable[[str, list[dict[str, Any]]], Awaitable[Any]],
        get_mode: Callable[[], str],
        get_phones: Callable[[], tuple[str, ...]],
        get_states: Callable[[], Awaitable[list[dict[str, Any]]]] | None = None,
        presence_path: Path | None = None,
        post_message: Callable[[str, str, str], Any] | None = post_to_inbox,
    ) -> None:
        self._path = store_path
        self._post_message = post_message
        self._call_service = call_service
        self._notify = notify
        self._set_mode = set_mode
        self._get_mode = get_mode
        self._get_phones = get_phones
        self._get_states = get_states
        self.presence = arrivals.Presence(presence_path)
        data = self._load()
        self.rules: list[dict[str, Any]] = data["rules"]
        self.last_runs: dict[str, dict[str, Any]] = data["lastRuns"]
        self.activity: list[dict[str, Any]] = data["activity"]
        self.settings: dict[str, Any] = data["settings"]
        self.messages: list[dict[str, Any]] = []
        self.broken: dict[str, str] = {}
        self._pending: dict[str, Pending] = data["pending"]
        self._prev_states: dict[str, str] = {}
        self._last_moment: float | None = None
        self._prev_mode: str | None = None
        self._held_since: dict[str, float] = {}
        self._held_done: set[str] = set()
        self._last_fired: dict[str, float] = {}
        self._sun_events: dict[str, list[float]] = {"sunset": [], "sunrise": []}
        self._states: list[dict[str, Any]] = []
        self._zone: Any = None

    # --- store ------------------------------------------------------------------------

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self._path.read_text())
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        rules: list[dict[str, Any]] = []
        for raw in data.get("rules") or []:
            try:
                rules.append(validate_rule(raw, rule_id=raw.get("id") if isinstance(raw, dict) and isinstance(raw.get("id"), str) else None))
            except RuleError as error:
                logger.warning("Dropped a stored rule that no longer checks out: %s", error)
        settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
        ids = {rule["id"] for rule in rules}
        pending: dict[str, Pending] = {}
        stored_pending = data.get("pending") if isinstance(data.get("pending"), dict) else {}
        for rule_id, raw in stored_pending.items():
            try:
                if rule_id not in ids or not isinstance(raw, dict) or not isinstance(raw.get("runAt"), (int, float)):
                    continue
                actions = [_action(action) for action in raw.get("actions") or []]
                if actions:
                    pending[rule_id] = Pending(run_at=float(raw["runAt"]), actions=actions)
            except RuleError as error:
                logger.warning("Dropped a saved rule wait that no longer checks out: %s", error)
        return {
            "pending": pending,
            "rules": rules[:MAX_RULES],
            "lastRuns": {key: value for key, value in (data.get("lastRuns") or {}).items() if isinstance(value, dict)},
            "activity": [item for item in data.get("activity") or [] if isinstance(item, dict)][:KEEP_ACTIVITY],
            "settings": {"departureCheck": settings.get("departureCheck") is not False},
        }

    def _save(self) -> None:
        ids = {rule["id"] for rule in self.rules}
        self.last_runs = {key: value for key, value in self.last_runs.items() if key in ids}
        try:
            write_text_atomic(self._path, json.dumps({
                "rules": self.rules, "lastRuns": self.last_runs, "activity": self.activity, "settings": self.settings,
                "pending": {
                    rule_id: {"runAt": pending.run_at, "actions": pending.actions}
                    for rule_id, pending in self._pending.items() if rule_id in ids
                },
            }))
        except OSError:
            logger.warning("Could not save the rules", exc_info=True)

    def find(self, rule_id: str) -> dict[str, Any] | None:
        return next((rule for rule in self.rules if rule["id"] == rule_id), None)

    def add(self, rule: dict[str, Any]) -> dict[str, Any]:
        """Store a rule that `validate_rule` has already checked."""
        if len(self.rules) >= MAX_RULES:
            raise RuleError(f"There are already {MAX_RULES} rules. Delete one first.")
        self.rules.append(rule)
        self._save()
        return rule

    def replace(self, rule_id: str, raw: Any) -> dict[str, Any]:
        index = next((i for i, rule in enumerate(self.rules) if rule["id"] == rule_id), None)
        if index is None:
            raise KeyError(rule_id)
        rule = validate_rule(raw, rule_id=rule_id)
        self.rules[index] = rule
        self._forget(rule_id)
        self._save()
        return rule

    def set_enabled(self, rule_id: str, enabled: bool) -> dict[str, Any]:
        rule = self.find(rule_id)
        if rule is None:
            raise KeyError(rule_id)
        rule["enabled"] = enabled
        if not enabled:
            self._pending.pop(rule_id, None)
        self._save()
        return rule

    def delete(self, rule_id: str) -> None:
        if self.find(rule_id) is None:
            raise KeyError(rule_id)
        self.rules = [rule for rule in self.rules if rule["id"] != rule_id]
        self._forget(rule_id)
        self._save()

    def _forget(self, rule_id: str) -> None:
        self._pending.pop(rule_id, None)
        self._held_since.pop(rule_id, None)
        self._held_done.discard(rule_id)
        self.broken.pop(rule_id, None)

    def set_settings(self, departure_check: bool) -> dict[str, Any]:
        self.settings = {**self.settings, "departureCheck": departure_check}
        self._save()
        return self.settings

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                **rule,
                "lastRun": self.last_runs.get(rule["id"]),
                "broken": self.broken.get(rule["id"]),
                "waitingUntil": self._pending[rule["id"]].run_at if rule["id"] in self._pending else None,
            }
            for rule in self.rules
        ]

    def recent_messages(self, moment: float | None = None) -> list[dict[str, Any]]:
        moment = moment if moment is not None else time.time()
        return [message for message in self.messages if moment - message["at"] < MESSAGE_SHOWN_S]

    def dismiss_message(self, message_id: str) -> None:
        self.messages = [message for message in self.messages if message["id"] != message_id]

    # --- the minute -------------------------------------------------------------------

    async def tick(self, states: list[dict[str, Any]], local: datetime, moment: float) -> list[str]:
        """Look at the house once; returns the ids of the rules that fired. Never raises."""
        try:
            return await self._tick(states, local, moment)
        except Exception:
            logger.exception("Rules: the minute's check failed")
            self._last_moment = moment
            return []

    async def _tick(self, states: list[dict[str, Any]], local: datetime, moment: float) -> list[str]:
        self._states = states
        self._zone = local.tzinfo
        by_id = {str(entity.get("entity_id")): entity for entity in states}
        try:
            mode = self._get_mode()
        except Exception:
            logger.warning("Rules: could not read the home mode", exc_info=True)
            mode = self._prev_mode or "home"
        try:
            phones = tuple(self._get_phones())
        except Exception:
            logger.warning("Rules: could not read the household phones", exc_info=True)
            phones = ()
        presence_events: list[dict[str, Any]] = []
        try:
            presence_events = self.presence.observe(states, phones, moment, local.tzinfo)
        except Exception:
            logger.warning("Rules: the arrivals check failed", exc_info=True)
        self._observe_sun(by_id.get("sun.sun"), moment)
        kinds = {event["kind"] for event in presence_events}
        fired: list[str] = []
        for rule in list(self.rules):
            rule_id = rule["id"]
            try:
                missing = [entity_id for entity_id in entities_in(rule) if entity_id not in by_id]
                if missing:
                    self.broken[rule_id] = f"Can't find {', '.join(missing)}."
                    self._held_since.pop(rule_id, None)
                    continue
                self.broken.pop(rule_id, None)
                triggered = self._triggered(rule, by_id, local, moment, mode, kinds)
                if not (triggered and rule["enabled"]):
                    continue
                if moment - self._last_fired.get(rule_id, float("-inf")) < MIN_GAP_S:
                    continue
                if not all(self._condition_holds(condition, by_id, local, mode, states) for condition in rule["conditions"]):
                    continue
                self._last_fired[rule_id] = moment
                self._pending.pop(rule_id, None)
                fired.append(rule_id)
                await self._run(rule, rule["actions"], by_id, moment)
            except Exception as error:
                logger.warning("Rule %s failed", rule.get("name"), exc_info=True)
                self.broken[rule_id] = f"Something went wrong: {error}"
        departure = next((event for event in presence_events if event["kind"] == "everyone_left"), None)
        if departure is not None:
            rule_alerted = any(self._alerts_on_departure(rule) for rule in self.rules if rule["id"] in fired)
            await self._departure_check(states, departure, send=not rule_alerted)
        for rule_id, pending in list(self._pending.items()):
            if moment < pending.run_at:
                continue
            self._pending.pop(rule_id, None)
            rule = self.find(rule_id)
            if rule is None or not rule["enabled"]:
                self._save()
                continue
            if moment - pending.run_at > STALE_WAIT_S:
                logger.info("Rule %s: dropped a wait that came due %d min ago", rule.get("name"), (moment - pending.run_at) // 60)
                record = {"at": moment, "ok": False, "text": "Skipped the steps after the wait: the panel was offline when they were due."}
                self.last_runs[rule_id] = record
                self.activity = ([{**record, "ruleId": rule_id, "ruleName": rule["name"]}] + self.activity)[:KEEP_ACTIVITY]
                self._save()
                continue
            try:
                await self._run(rule, pending.actions, by_id, moment)
            except Exception as error:
                logger.warning("Rule %s failed after its wait", rule.get("name"), exc_info=True)
                self.broken[rule_id] = f"Something went wrong: {error}"
        self._prev_states = {entity_id: str(entity.get("state")) for entity_id, entity in by_id.items()}
        self._prev_mode = mode
        self._last_moment = moment
        return fired

    # --- triggers ---------------------------------------------------------------------

    def _window_start(self, moment: float) -> float:
        if self._last_moment is None or moment - self._last_moment > CATCH_UP_S:
            return moment - 60
        return self._last_moment

    def _triggered(self, rule: dict[str, Any], by_id: dict[str, dict[str, Any]], local: datetime, moment: float, mode: str, presence: set[str]) -> bool:
        trigger = rule["trigger"]
        kind = trigger["type"]
        if kind == "state":
            return self._state_trigger(rule["id"], trigger, by_id[trigger["entityId"]], moment)
        if kind == "mode":
            return self._prev_mode is not None and self._prev_mode != trigger["mode"] and mode == trigger["mode"]
        if kind == "presence":
            return trigger["event"] in presence
        if moment - self._last_fired.get(rule["id"], float("-inf")) < REPEAT_GUARD_S:
            return False
        start = self._window_start(moment)
        if kind == "time":
            return self._time_trigger(trigger, local, moment - start)
        offset = trigger["offsetMinutes"] * 60
        return any(start < event + offset <= moment for event in self._sun_events[trigger["event"]])

    def _state_trigger(self, rule_id: str, trigger: dict[str, Any], entity: dict[str, Any], moment: float) -> bool:
        entity_id, wanted = trigger["entityId"], trigger["to"]
        now = str(entity.get("state"))
        if now != wanted:
            self._held_since.pop(rule_id, None)
            self._held_done.discard(rule_id)
            return False
        before = self._prev_states.get(entity_id)
        changed_at = _timestamp(entity.get("last_changed"))
        flipped_between = changed_at is not None and self._last_moment is not None and changed_at > self._last_moment
        if before is not None and (before != wanted or flipped_between):
            since = changed_at if changed_at is not None and self._last_moment is not None and self._last_moment < changed_at <= moment else moment
            self._held_since[rule_id] = since
            self._held_done.discard(rule_id)
        if rule_id not in self._held_since or rule_id in self._held_done:
            return False
        if moment - self._held_since[rule_id] >= trigger["forMinutes"] * 60:
            self._held_done.add(rule_id)
            return True
        return False

    @staticmethod
    def _time_trigger(trigger: dict[str, Any], local: datetime, window_s: float) -> bool:
        hour, minute = (int(part) for part in trigger["at"].split(":"))
        previous = local - timedelta(seconds=window_s)
        for day in {previous.date(), local.date()}:
            target = datetime.combine(day, clock_time(hour, minute), tzinfo=local.tzinfo)
            if previous < target <= local and (not trigger["weekdays"] or target.weekday() in trigger["weekdays"]):
                return True
        return False

    def _observe_sun(self, sun: dict[str, Any] | None, moment: float) -> None:
        if not sun:
            return
        attributes = sun.get("attributes") or {}
        for event, key, state in (("sunset", "next_setting", "below_horizon"), ("sunrise", "next_rising", "above_horizon")):
            seen = [at for at in self._sun_events[event] if abs(moment - at) < 2 * 86400]
            for at in (_timestamp(attributes.get(key)), _timestamp(sun.get("last_changed")) if sun.get("state") == state else None):
                if at is not None and all(abs(at - other) > 1 for other in seen):
                    seen.append(at)
            self._sun_events[event] = seen[-12:]

    # --- conditions -------------------------------------------------------------------

    @staticmethod
    def _condition_holds(condition: dict[str, Any], by_id: dict[str, dict[str, Any]], local: datetime, mode: str, states: list[dict[str, Any]]) -> bool:
        kind = condition["type"]
        if kind == "mode":
            return mode in condition["modes"]
        if kind == "time":
            after, before = (clock_time(*(int(part) for part in value.split(":"))) for value in (condition["after"], condition["before"]))
            return hatch.within(local.time(), after, before)
        if kind == "state":
            return str((by_id.get(condition["entityId"]) or {}).get("state")) == condition["state"]
        if kind == "sun":
            sun_state = (by_id.get("sun.sun") or {}).get("state")
            if sun_state not in ("above_horizon", "below_horizon"):
                return False
            return (sun_state == "above_horizon") == (condition["sun"] == "up")
        return bool(open_things(states))

    # --- actions ----------------------------------------------------------------------

    async def _run(self, rule: dict[str, Any], actions: list[dict[str, Any]], by_id: dict[str, dict[str, Any]], moment: float) -> None:
        done: list[str] = []
        problems: list[str] = []
        for index, action in enumerate(actions):
            kind = action["type"]
            if kind == "wait":
                self._pending[rule["id"]] = Pending(run_at=moment + action["minutes"] * 60, actions=actions[index + 1:])
                done.append(f"Waiting {action['minutes']} min")
                break
            try:
                done.append(await self._act(rule, action, by_id, moment))
            except Exception as error:  # noqa: BLE001 - one action failing must not stop the rest
                logger.warning("Rule %s: an action failed", rule["name"], exc_info=True)
                problems.append(str(error) or "An action failed")
        text = ". ".join(done + problems) + "."
        record = {"at": moment, "ok": not problems, "text": text}
        self.last_runs[rule["id"]] = record
        self.activity = ([{**record, "ruleId": rule["id"], "ruleName": rule["name"]}] + self.activity)[:KEEP_ACTIVITY]
        self._save()

    async def _act(self, rule: dict[str, Any], action: dict[str, Any], by_id: dict[str, dict[str, Any]], moment: float) -> str:
        kind = action["type"]
        if kind == "service":
            entity_id, service = action["entityId"], action["service"]
            domain = entity_id.split(".", 1)[0]
            entity = by_id.get(entity_id)
            reason = refusal(domain, service, entity_id, entity)
            if reason:
                raise RuleError(reason)
            await self._call_service(domain, service, {"entity_id": entity_id})
            return f"{_SERVICE_WORDS.get(service, service)} {_name(entity, entity_id)}"
        if kind == "mode":
            await self._set_mode(action["mode"], self._states)
            return f"Set home mode to {action['mode'].capitalize()}"
        if kind == "notify":
            message = action["message"]
            if action.get("listOpen"):
                things = open_things(self._states)
                if things:
                    message = f"{message} {', '.join(things)}."
            await self._notify(rule["name"], message)
            return "Sent a phone alert"
        self.messages = ([{"id": uuid.uuid4().hex[:10], "at": moment, "ruleId": rule["id"], "ruleName": rule["name"], "message": action["message"]}] + self.messages)[:KEEP_MESSAGES]
        if self._post_message is not None:
            try:
                self._post_message(rule["name"], action["message"], f"rule-{rule['id']}")
            except Exception:
                logger.warning("Could not post a rule's message to the inbox", exc_info=True)
        return "Showed a message on the panel"

    async def run_now(self, rule_id: str) -> dict[str, Any]:
        """Run a rule's actions now, for trying it out. Waits still wait."""
        rule = self.find(rule_id)
        if rule is None:
            raise KeyError(rule_id)
        if self._get_states is not None:
            self._states = await self._get_states()
        by_id = {str(entity.get("entity_id")): entity for entity in self._states}
        moment = time.time()
        self._pending.pop(rule_id, None)
        await self._run(rule, rule["actions"], by_id, moment)
        return self.last_runs[rule_id]

    @staticmethod
    def _alerts_on_departure(rule: dict[str, Any]) -> bool:
        """An "everyone left" rule that sends a phone alert straight away (before any wait)."""
        trigger = rule.get("trigger") or {}
        if trigger.get("type") != "presence" or trigger.get("event") != "everyone_left":
            return False
        for action in rule.get("actions") or []:
            if action.get("type") == "wait":
                return False
            if action.get("type") == "notify":
                return True
        return False

    async def _departure_check(self, states: list[dict[str, Any]], event: dict[str, Any], send: bool = True) -> None:
        if not self.settings.get("departureCheck"):
            return
        items, _ = morning_run.left_behind(states)
        labels = [str(item["label"]) for item in items]
        event["leftBehind"] = labels
        self.presence._save()
        if not labels or not send:
            return
        shown = labels[:8] + ([f"{len(labels) - 8} more"] if len(labels) > 8 else [])
        try:
            await self._notify("Everyone left", f"Still unlocked, open or on: {', '.join(shown)}.")
        except Exception:
            logger.warning("Could not send the departure check", exc_info=True)


def household_sender(get_targets: Callable[[], Awaitable[tuple[str, ...]]], phone_notifier: notifier.Notifier) -> NotifyFn:
    """Send a rule's alert to the household phones (the same phones as the other alerts)."""

    async def send(title: str, message: str) -> None:
        targets = await get_targets()
        if not targets:
            raise RuntimeError("No phones are set up for alerts")
        tag = "rule-" + (re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "alert")
        if not await phone_notifier.send(notifier.Message(key=tag, title=title, message=message, tag=tag), targets):
            raise RuntimeError("The phone alert didn't go through")

    return send


# --- API -----------------------------------------------------------------------------


def build_router(engine: RuleEngine) -> APIRouter:
    router = APIRouter()

    def _missing() -> HTTPException:
        return HTTPException(404, "That rule doesn't exist any more.")

    def _bad(error: RuleError) -> HTTPException:
        return HTTPException(422, str(error))

    @router.get("/api/rules")
    async def list_rules() -> dict[str, Any]:
        return {"rules": engine.describe(), "settings": engine.settings, "maxRules": MAX_RULES}

    @router.post("/api/rules", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def create_rule(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        try:
            return engine.add(validate_rule(payload))
        except RuleError as error:
            raise _bad(error) from error

    @router.put("/api/rules/settings", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def save_settings(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        if not isinstance(payload.get("departureCheck"), bool):
            raise HTTPException(422, "departureCheck must be true or false.")
        return engine.set_settings(payload["departureCheck"])

    @router.get("/api/rules/templates")
    async def templates() -> dict[str, Any]:
        return {"templates": TEMPLATES}

    @router.post("/api/rules/templates/{template_id}", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def add_template(template_id: str, payload: dict[str, Any] | None = Body(None)) -> dict[str, Any]:
        entity_ids = (payload or {}).get("entityIds")
        try:
            return engine.add(rule_from_template(template_id, entity_ids if isinstance(entity_ids, list) else None))
        except RuleError as error:
            raise _bad(error) from error

    @router.get("/api/rules/activity")
    async def activity() -> dict[str, Any]:
        return {"activity": engine.activity[:30], "messages": engine.recent_messages()}

    @router.get("/api/rules/messages")
    async def messages() -> dict[str, Any]:
        """Messages rules asked to show on the panel, newest first, from the last 12 hours."""
        return {"messages": engine.recent_messages()}

    @router.post("/api/rules/messages/{message_id}/dismiss")
    async def dismiss(message_id: str) -> dict[str, Any]:
        engine.dismiss_message(message_id)
        return {"messages": engine.recent_messages()}

    @router.put("/api/rules/{rule_id}", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def update_rule(rule_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        try:
            return engine.replace(rule_id, payload)
        except KeyError as error:
            raise _missing() from error
        except RuleError as error:
            raise _bad(error) from error

    @router.put("/api/rules/{rule_id}/enabled", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def enable_rule(rule_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        if not isinstance(payload.get("enabled"), bool):
            raise HTTPException(422, "enabled must be true or false.")
        try:
            return engine.set_enabled(rule_id, payload["enabled"])
        except KeyError as error:
            raise _missing() from error

    @router.delete("/api/rules/{rule_id}", dependencies=[Depends(panel_lock.require_unlock("settings"))])
    async def delete_rule(rule_id: str) -> dict[str, Any]:
        try:
            engine.delete(rule_id)
        except KeyError as error:
            raise _missing() from error
        return {"deleted": rule_id}

    @router.post("/api/rules/{rule_id}/run", dependencies=[Depends(panel_lock.require_unlock("routines"))])
    async def run_rule(rule_id: str) -> dict[str, Any]:
        try:
            return await engine.run_now(rule_id)
        except KeyError as error:
            raise _missing() from error
        except Exception as error:
            raise HTTPException(502, "Couldn't read the house from Home Assistant.") from error

    @router.get("/api/presence")
    async def presence() -> dict[str, Any]:
        """Who is home by the household phones, and recent arrivals, departures and garage events."""
        return {**engine.presence.status(), "settings": engine.settings}

    return router

"""Laundry done: says when a washer or dryer finishes, and again if a washer load is forgotten.

LG machines (and others) report "end" for half a minute and then switch off, so waiting for a
"finished" state misses most loads. Instead the last phase seen is remembered: a machine that goes
off from a closing phase (spinning, cooling) has finished; one that goes off mid-wash was stopped.

A washer load counts as moved once a dryer starts, the washer starts again, or someone says so. A
dryer load is announced once and not nagged about. Phones stay quiet in Night, Away and Vacation
mode; a washer load still waiting is mentioned when that mode ends.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

from . import inbox, laundry_time
from .atomic import write_text_atomic

logger = logging.getLogger(__name__)

DONE = {"end", "ended", "complete", "completed", "finished", "finish", "done", "cycle_finished"}
BUSY = {"running", "run", "washing", "rinsing", "rinse", "spinning", "spin", "drying", "cooling", "wrinkle_care", "detecting",
        "prewash", "pause", "paused", "refreshing", "add_drain", "detergent_amount", "rinse_hold", "initial"}
CLOSING = {"spinning", "spin", "cooling", "wrinkle_care", "drying"}
PAUSED = {"pause", "paused"}
UNKNOWN = {"unavailable", "unknown", "", "none"}
REMIND_AFTER_S = 90 * 60.0  # most loads here move within 75 minutes
FORGET_AFTER_S = 14 * 3600.0
QUIET_MODES = ("night", "away", "vacation")
WORDS = {"detecting": "Weighing the load", "initial": "Getting ready", "pause": "Paused", "paused": "Paused", "wrinkle_care": "Keeping it from creasing"}

Entity = dict[str, Any]


def kind_of(entity: Entity) -> str | None:
    """`washer` or `dryer` for a sensor that reports the machine's cycle, else None."""
    entity_id = str(entity.get("entity_id", ""))
    if not entity_id.startswith("sensor."):
        return None
    attributes = entity.get("attributes") or {}
    text = f"{entity_id[7:]} {attributes.get('friendly_name') or ''}".lower().replace("_", " ")
    if "dishwasher" in text or not re.search(r"\b(washer|dryer|washing machine)\b", text):
        return None
    options = {str(option).lower() for option in attributes.get("options") or []}
    if not (options & DONE and options & BUSY) and not (not options and str(entity.get("state")).lower() in DONE | BUSY):
        return None
    return "dryer" if "dryer" in text else "washer"


def _stamp(value: Any) -> float | None:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.timestamp() if moment.tzinfo else None


def _ends_at(entity: Entity, kind: str, states: list[Entity]) -> float | None:
    entity_id = _ends_id(entity, kind, states)
    return next((_stamp(other.get("state")) for other in states if other.get("entity_id") == entity_id), None) if entity_id else None


def _ends_id(entity: Entity, kind: str, states: list[Entity]) -> str | None:
    """The machine's own finish time: a timestamp sensor sharing the status sensor's name."""
    stem = str(entity["entity_id"]).split(kind)[0] + kind
    return next((str(other["entity_id"]) for other in states if str(other.get("entity_id", "")).startswith(stem)
                 and "remaining" in str(other["entity_id"]) and (other.get("attributes") or {}).get("device_class") == "timestamp"), None)


def ago(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    return f"{minutes} min" if minutes < 90 else f"{round(minutes / 60)} hours"


class Laundry:
    def __init__(self, path: Path, notify: Callable[[str, str], Awaitable[None]] | None = None) -> None:
        self._path, self._notify = path, notify
        try:
            saved = json.loads(path.read_text())
        except (OSError, ValueError):
            saved = {}
        self._machines: dict[str, dict[str, Any]] = {key: value for key, value in saved.items() if isinstance(value, dict)} if isinstance(saved, dict) else {}

    def _save(self) -> None:
        try:
            write_text_atomic(self._path, json.dumps(self._machines))
        except OSError:
            logger.warning("Could not save the laundry state", exc_info=True)

    def _moved(self, entity_id: str) -> None:
        self._machines[entity_id]["doneAt"] = None
        inbox.resolve(f"laundry:{entity_id}")

    async def tick(self, states: list[Entity], mode: str, now: float) -> None:
        before = json.dumps(self._machines, sort_keys=True)
        started: set[str] = set()
        finished: list[str] = []
        for entity in states:
            kind = kind_of(entity)
            state = str(entity.get("state")).lower()
            if kind is None or state in UNKNOWN:
                continue  # a dropout mid-cycle must not end the cycle
            entity_id = str(entity["entity_id"])
            first = entity_id not in self._machines
            item = self._machines.setdefault(entity_id, {"phase": None, "doneAt": None, "told": None, "reminded": False})
            item["kind"] = kind
            phase = item["phase"]
            if state in BUSY:
                if phase in (None, "done") and state not in ("initial", "wrinkle_care", *PAUSED):
                    started.add(entity_id)
                # Off for less than a minute between two loads is easily missed; back to work after cooling is a new load.
                if state not in ("initial", *PAUSED) and (entity_id in started or (phase in CLOSING and state not in CLOSING)):
                    item.update(startedAt=_stamp(entity.get("last_changed")) or now, said=None)
                began = item.get("startedAt")
                if began and item.get("said") is None and laundry_time.SETTLED_S <= now - began <= 4 * laundry_time.SETTLED_S:
                    ends = _ends_at(entity, kind, states)
                    item["said"] = round((ends - began) / 60) if ends else None
                # A pause keeps the phase it interrupted; "initial" alone is only the machine being switched on.
                if state != "initial" and not (state in PAUSED and phase):
                    item["phase"] = state
                continue
            changed = _stamp(entity.get("last_changed")) or now
            ended = phase in CLOSING if state not in DONE else phase != "done" and not first
            if ended and now - changed < FORGET_AFTER_S:
                item.update(doneAt=changed, told=None, reminded=False)
                finished.append(entity_id)
            # While it still says "end" the cycle stays marked, so switching off is not a second finish.
            item["phase"] = "done" if state in DONE else None
            item["startedAt"] = None
        for entity_id in started:
            self._moved(entity_id)
            if self._machines[entity_id]["kind"] == "dryer":
                for other, item in self._machines.items():
                    if item["kind"] == "washer" and item["doneAt"]:
                        self._moved(other)
        quiet = mode in QUIET_MODES
        for entity_id, item in self._machines.items():
            if not item["doneAt"]:
                continue
            waited, washer = now - item["doneAt"], item["kind"] == "washer"
            if waited > FORGET_AFTER_S:
                self._moved(entity_id)
                continue
            if entity_id in finished:
                self._post(entity_id, item, "Washer is done" if washer else "Dryer is done", "Move the load to the dryer." if washer else "The load is ready to take out.", "info")
                if not quiet:
                    item["told"] = now
                    await self._send("Washer is done" if washer else "Dryer is done", "Move the load to the dryer." if washer else "The load is ready to take out.")
            elif washer and not item["reminded"] and not quiet and waited >= REMIND_AFTER_S:
                item["reminded"] = True
                title, message = "Laundry is still in the washer", f"It finished {ago(waited)} ago."
                self._post(entity_id, item, title, message, "warning")
                await self._send(title, message)
        if json.dumps(self._machines, sort_keys=True) != before:
            self._save()

    @staticmethod
    def _post(entity_id: str, item: dict[str, Any], title: str, message: str, severity: str) -> None:
        inbox.post("devices", title, message, severity, entity_id, key=f"laundry:{entity_id}", occurrence=str(round(item["doneAt"])))

    async def _send(self, title: str, message: str) -> None:
        if self._notify is None:
            return
        try:
            await self._notify(title, message)
        except Exception:  # noqa: BLE001 - it is in the inbox either way
            logger.warning("Could not send the laundry note", exc_info=True)

    def history_ids(self, states: list[Entity]) -> dict[str, str]:
        """Status sensor to finish-time sensor, for machines that report one."""
        return {str(entity["entity_id"]): ends for entity in states if (kind := kind_of(entity)) and (ends := _ends_id(entity, kind, states))}

    def learn(self, entity_id: str, status: list[tuple[float, str]], ends: list[tuple[float, str]]) -> None:
        """Adds the loads in the recorder to those already known."""
        item = self._machines.get(entity_id)
        if item is None:
            return
        said = [(at, end) for at, value in ends if (end := _stamp(value)) is not None]
        merged = laundry_time.merge(item.get("runs") or [], laundry_time.runs(status, said, BUSY, DONE, {"initial", *PAUSED}))
        if merged != item.get("runs"):
            item["runs"] = merged
            self._save()

    def emptied(self, entity_id: str) -> bool:
        item = self._machines.get(entity_id)
        if not item or not item["doneAt"]:
            return False
        self._moved(entity_id)
        self._save()
        return True

    def status(self, states: list[Entity], now: float) -> list[dict[str, Any]]:
        """Each machine now: `running`, `waiting` (finished, not emptied) or `idle`; washers first."""
        rows = []
        for entity in states:
            kind = kind_of(entity)
            if kind is None:
                continue
            entity_id, state = str(entity["entity_id"]), str(entity.get("state")).lower()
            known = self._machines.get(entity_id) or {}
            done_at = known.get("doneAt")
            busy = state in BUSY and state != "initial"
            ends = _ends_at(entity, kind, states) if busy else None
            machine = max(1, round((ends - now) / 60)) if ends and ends > now else None
            elapsed = (now - known["startedAt"]) / 60 if known.get("startedAt") else 0.0
            minutes, sure = laundry_time.left(known.get("runs") or [], known.get("said"), elapsed, machine, state in CLOSING) if busy else (None, False)
            word = WORDS.get(state, state.replace("_", " ").capitalize())
            if kind == "dryer" and state == "running":
                word = "Drying"
            elif state == "running":
                word = "Washing"
            if busy:
                # Until enough loads are known a dryer's own figure is a minimum: it adds time while the load is damp.
                detail = f"{word} · {'about' if sure or kind == 'washer' else 'at least'} {minutes} min left" if minutes and state not in PAUSED else word
            elif done_at:
                detail = f"Finished {ago(now - done_at)} ago"
            else:
                detail = "Not reporting" if state in UNKNOWN else "Off"
            rows.append({
                "id": entity_id, "kind": kind, "name": kind.capitalize(), "status": "running" if busy else "waiting" if done_at else "idle",
                "detail": detail, "minutesLeft": minutes, "late": bool(done_at and not busy and kind == "washer" and now - done_at >= REMIND_AFTER_S),
            })
        return sorted(rows, key=lambda row: (row["kind"] != "washer", row["id"]))

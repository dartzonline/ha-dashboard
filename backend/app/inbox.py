"""The notifications inbox: one list of every alert the panel raised, kept in `inbox.json`.

Anything can post to it through `post(source, title, message, severity, entity_id, key)`. Posts
with the same `key` are one item: a repeat bumps its count and time instead of adding a row, and
reopens it if someone had marked it done. Callers that re-check an ongoing condition every
minute (a garage still open) pass `occurrence` too: the same key and occurrence is the same
event, so it only refreshes the text, while a new occurrence counts as a repeat.

Kept: 500 items and 30 days. Open items sort first, then recent done ones.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import APIRouter, HTTPException

from . import bins
from .atomic import write_text_atomic
from .storage import data_file

logger = logging.getLogger(__name__)

KEEP_ITEMS = 500
KEEP_S = 30 * 86400.0
SEVERITIES = ("critical", "warning", "info")
SOURCES = ("house watch", "phones", "devices", "pet", "bins", "rules", "system")
SEVERITY_RANK = {name: rank for rank, name in enumerate(SEVERITIES)}


class Inbox:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self.items: list[dict[str, Any]] = self._load()

    def _load(self) -> list[dict[str, Any]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        items = raw.get("items") if isinstance(raw, dict) else None
        return [item for item in items if isinstance(item, dict) and "id" in item] if isinstance(items, list) else []

    def _save(self) -> None:
        try:
            write_text_atomic(self.path, json.dumps({"items": self.items}, separators=(",", ":")))
        except OSError as error:
            logger.warning("Could not save the inbox: %s", error)

    def _prune(self, now: float) -> None:
        cutoff = now - KEEP_S
        kept = [item for item in self.items if item["updated"] >= cutoff]
        if len(kept) > KEEP_ITEMS:
            # Open items survive the cap first; among the rest the newest win.
            kept.sort(key=lambda item: (item["doneAt"] is not None, -item["updated"]))
            kept = kept[:KEEP_ITEMS]
        self.items = kept

    def _find(self, key: str) -> dict[str, Any] | None:
        for item in self.items:
            if item.get("key") == key:
                return item
        return None

    def post(
        self, source: str, title: str, message: str = "", severity: str = "info",
        entity_id: str | None = None, key: str | None = None, occurrence: str | None = None,
        now: float | None = None,
    ) -> dict[str, Any]:
        moment = now if now is not None else time.time()
        severity = severity if severity in SEVERITY_RANK else "info"
        with self._lock:
            item = self._find(key) if key else None
            if item is not None:
                same_event = occurrence is not None and item.get("occurrence") == occurrence
                changed = item["title"] != title or item["message"] != message or item["severity"] != severity
                item.update(title=title, message=message, severity=severity, entityId=entity_id or item.get("entityId"))
                if not same_event:
                    item["count"] = int(item.get("count", 1)) + 1
                    item["updated"] = moment
                    item["doneAt"] = None
                    item["ackAt"] = None
                    item["occurrence"] = occurrence
                elif not changed:
                    return dict(item)
            else:
                item = {
                    "id": uuid.uuid4().hex[:12], "key": key, "occurrence": occurrence, "source": source,
                    "title": title, "message": message, "severity": severity, "entityId": entity_id,
                    "created": moment, "updated": moment, "doneAt": None, "ackAt": None, "count": 1,
                }
                self.items.append(item)
            self._prune(moment)
            self._save()
            return dict(item)

    def resolve(self, key: str, now: float | None = None) -> bool:
        """The condition behind `key` is over: mark its open item done. Returns whether one was."""
        with self._lock:
            item = self._find(key)
            if item is None or item["doneAt"] is not None:
                return False
            item["doneAt"] = now if now is not None else time.time()
            self._save()
            return True

    def mark_done(self, item_id: str, now: float | None = None) -> dict[str, Any] | None:
        with self._lock:
            for item in self.items:
                if item["id"] == item_id:
                    if item["doneAt"] is None:
                        item["doneAt"] = now if now is not None else time.time()
                        self._save()
                    return dict(item)
        return None

    def acknowledge(self, item_id: str, now: float | None = None) -> dict[str, Any] | None:
        """Seen on the banner: stops the banner, keeps the item open."""
        with self._lock:
            for item in self.items:
                if item["id"] == item_id:
                    if item.get("ackAt") is None:
                        item["ackAt"] = now if now is not None else time.time()
                        self._save()
                    return dict(item)
        return None

    def mark_all_done(self, now: float | None = None) -> int:
        moment = now if now is not None else time.time()
        with self._lock:
            count = 0
            for item in self.items:
                if item["doneAt"] is None:
                    item["doneAt"] = moment
                    count += 1
            if count:
                self._save()
            return count

    def open_items(self) -> list[dict[str, Any]]:
        rows = [item for item in self.items if item["doneAt"] is None]
        rows.sort(key=lambda item: (SEVERITY_RANK.get(item["severity"], 2), -item["updated"]))
        return rows

    def done_items(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = [item for item in self.items if item["doneAt"] is not None]
        rows.sort(key=lambda item: -item["doneAt"])
        return rows[:limit]

    def counts(self) -> dict[str, int]:
        open_rows = self.open_items()
        return {
            "open": len(open_rows),
            "critical": sum(1 for item in open_rows if item["severity"] == "critical"),
            "banner": sum(1 for item in open_rows if item["severity"] == "critical" and item.get("ackAt") is None),
        }


def _public(item: dict[str, Any]) -> dict[str, Any]:
    iso = lambda value: datetime.fromtimestamp(value).astimezone().isoformat() if value is not None else None  # noqa: E731
    return {
        "id": item["id"], "source": item["source"], "title": item["title"], "message": item["message"],
        "severity": item["severity"], "entityId": item.get("entityId"), "count": item.get("count", 1),
        "created": iso(item["created"]), "updated": iso(item["updated"]), "doneAt": iso(item["doneAt"]),
        "acknowledged": item.get("ackAt") is not None,
    }


# --- The shared inbox other modules post to --------------------------------------------------

_default: Inbox | None = None


def default() -> Inbox:
    global _default
    if _default is None:
        _default = Inbox(data_file("inbox.json"))
    return _default


def post(
    source: str, title: str, message: str = "", severity: str = "info",
    entity_id: str | None = None, key: str | None = None, occurrence: str | None = None,
) -> dict[str, Any] | None:
    """Add an alert to the household inbox. Never raises: an inbox problem must not stop an alert."""
    try:
        return default().post(source, title, message, severity, entity_id, key, occurrence)
    except Exception as error:  # noqa: BLE001
        logger.warning("Could not post to the inbox: %s", error)
        return None


def resolve(key: str) -> bool:
    try:
        return default().resolve(key)
    except Exception as error:  # noqa: BLE001
        logger.warning("Could not resolve an inbox item: %s", error)
        return False


# --- Feeding the existing alert sources in ---------------------------------------------------

WATCH_SEVERITIES = ("critical", "warning")


def sync_house_watch(box: Inbox, report_journal: list[dict[str, Any]], now: float | None = None) -> None:
    """Open house-watch findings become inbox items; a finding that ends marks its item done."""
    open_keys: set[str] = set()
    for entry in report_journal:
        if entry.get("endedAt") is not None or entry.get("severity") not in WATCH_SEVERITIES:
            continue
        key = f"watch:{entry['rule']}:{entry['entityId']}"
        open_keys.add(key)
        started = float(entry["startedAt"])
        occurrence = f"{started:.0f}"
        # `startedAt` is worked out from Home Assistant's last_changed each minute and can wobble
        # by a second; within two minutes it is the same finding, not a repeat.
        existing = box._find(key)
        previous = existing.get("occurrence") if existing else None
        try:
            if previous is not None and abs(float(previous) - started) < 120:
                occurrence = previous
        except ValueError:
            pass
        box.post(
            "house watch", entry["name"], entry.get("detail", ""), entry["severity"], entry["entityId"],
            key=key, occurrence=occurrence, now=now,
        )
    for item in list(box.items):
        key = item.get("key") or ""
        if key.startswith("watch:") and item["doneAt"] is None and key not in open_keys:
            box.resolve(key, now)


def sync_bins(box: Inbox, status: dict[str, Any], now: float | None = None) -> None:
    """Bin night and pickup morning are one item per pickup; it closes once the bins are out."""
    key = f"bins:{status.get('pickupDate')}"
    if status.get("phase") in ("evening", "morning") and status.get("title"):
        box.post("bins", status["title"], status.get("message") or "", "info", key=key, occurrence=status.get("pickupDate"), now=now)
    else:
        for item in list(box.items):
            if (item.get("key") or "").startswith("bins:") and item["doneAt"] is None:
                box.resolve(item["key"], now)


async def tick(watcher: Any, get_zone: Callable[[], Awaitable[Any]], overrides: dict[str, Any]) -> None:
    """Per-minute sync, called from `watch_tick` in main.py."""
    try:
        box = default()
        if watcher is not None:
            sync_house_watch(box, watcher.report_journal())
        zone = await get_zone()
        sync_bins(box, bins.status(datetime.now(zone), bins.schedule_from_overrides(overrides), bins.load_done_for()))
    except Exception as error:  # noqa: BLE001 - the inbox must never stop the minute's other work
        logger.warning("Inbox sync failed: %s", error)


# Phone messages already covered by their own sync above, or not worth keeping.
_PHONE_SKIP = ("watch:", "bins:", "test")


def mirror_sends(send: Callable[..., Awaitable[bool]]) -> Callable[..., Awaitable[bool]]:
    """Wrap `Notifier.send` so every phone notification also lands in the inbox."""

    async def wrapped(message: Any, targets: tuple[str, ...]) -> bool:
        delivered = await send(message, targets)
        key = str(getattr(message, "key", ""))
        if not key.startswith(_PHONE_SKIP):
            severity = "critical" if getattr(message, "critical", False) else "warning" if key.startswith("forecast:") else "info"
            post("phones", message.title, message.message, severity, key=f"phone:{message.tag}", occurrence=key)
        return delivered

    return wrapped


# --- API ----------------------------------------------------------------------------------------

router = APIRouter(prefix="/api/inbox", tags=["inbox"])


@router.get("")
def list_inbox(done_limit: int = 100) -> dict[str, Any]:
    box = default()
    return {
        "open": [_public(item) for item in box.open_items()],
        "done": [_public(item) for item in box.done_items(max(1, min(done_limit, KEEP_ITEMS)))],
        "counts": box.counts(),
    }


@router.get("/count")
def inbox_count() -> dict[str, Any]:
    box = default()
    banner = [item for item in box.open_items() if item["severity"] == "critical" and item.get("ackAt") is None]
    return {**box.counts(), "bannerItems": [_public(item) for item in banner[:3]]}


@router.post("/done-all")
def inbox_done_all() -> dict[str, Any]:
    return {"done": default().mark_all_done(), "counts": default().counts()}


@router.post("/{item_id}/done")
def inbox_done(item_id: str) -> dict[str, Any]:
    item = default().mark_done(item_id)
    if item is None:
        raise HTTPException(404, "No such inbox item")
    return {"item": _public(item), "counts": default().counts()}


@router.post("/{item_id}/ack")
def inbox_ack(item_id: str) -> dict[str, Any]:
    item = default().acknowledge(item_id)
    if item is None:
        raise HTTPException(404, "No such inbox item")
    return {"item": _public(item), "counts": default().counts()}

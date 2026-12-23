"""Storm prep: a short checklist when wind, a freeze, snow, ice, storms or heavy rain are close.

The forecast rules live in `weather_advice`; this takes the ones worth preparing for between now and
tomorrow night and turns them into things to do. What the panel can see for itself (garage, doors,
heating, the car) it checks; the rest is ticked off by hand, and ticks last until the weather passes.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from . import house_watch, inbox, morning_run, silence
from .atomic import write_text_atomic

logger = logging.getLogger(__name__)

SOON = ("today", "tonight", "tomorrow")
KINDS = ("wind", "storm", "ice", "snow", "freeze", "rain")
# A phone is only worth buzzing for these; the rest wait in the inbox and on Home.
PHONE_KINDS = ("ice", "snow", "freeze")
SEVERITIES = ("info", "warning", "critical")
KEEP_TICKS_S = 36 * 3600.0
LOW_CHARGE = 60

BY_HAND: dict[str, tuple[tuple[str, ...], str, str]] = {
    "furniture": (("wind", "storm"), "Tie down or bring in patio furniture", "Cushions, umbrella and anything light"),
    "charge": (("severe-wind", "storm", "ice", "snow"), "Charge phones and power banks", "In case the power goes out"),
    "taps": (("freeze",), "Unhook hoses and cover outside taps", ""),
    "pipes": (("hard-freeze",), "Drip taps, open sink cabinets", "On outside walls, overnight"),
    "plants": (("freeze",), "Bring plants in or cover them", ""),
    "salt": (("ice", "snow"), "Salt the steps and driveway", ""),
    "gutters": (("rain",), "Check the gutters and drains are clear", ""),
}

Entity = dict[str, Any]


def threats(advice: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first forecast warning of each kind that is close enough, and bad enough, to prepare for."""
    found: dict[str, dict[str, Any]] = {}
    for item in advice:
        rule = str(item["id"]).split(":", 1)[0]
        # Any freeze matters to pipes and plants, even one the forecast only mentions in passing.
        if rule in KINDS and item["window"] in SOON and (item["severity"] != "info" or rule == "freeze"):
            known = found.get(rule)
            if known is None or (item["severity"] == "critical" and known["severity"] != "critical") or (rule == "freeze" and known["severity"] == "info" and item["severity"] != "info"):
                found[rule] = {**item, "kind": rule}
    return sorted(found.values(), key=lambda item: ({"critical": 0, "warning": 1}.get(item["severity"], 2), KINDS.index(item["kind"])))


def checklist(
    weather: list[dict[str, Any]], states: list[Entity], silent: list[dict[str, Any]], bins: dict[str, Any], plan: dict[str, Any] | None, ticked: set[str],
) -> list[dict[str, Any]]:
    """Rows `{id, status, label, detail, byHand}`; open ones first."""
    if not weather:
        return []
    kinds = {item["kind"] for item in weather}
    if any(item["kind"] == "freeze" and item["severity"] != "info" for item in weather):
        kinds.add("hard-freeze")
    if any(item["kind"] == "wind" and item["severity"] == "critical" for item in weather):
        kinds.add("severe-wind")
    rows: list[dict[str, Any]] = []

    def seen(row_id: str, status: str, label: str, detail: str = "") -> None:
        rows.append({"id": row_id, "status": status, "label": label, "detail": detail, "byHand": False})

    quiet = {item["entityId"] for item in silent}
    unsure = [str(item["name"]) for item in silent if item["kind"] in ("door", "garage")]
    openings = [entity for entity in states if silence.kind_of(entity) in ("door", "garage") and not silence.is_inside(entity) and not house_watch._is_car(entity) and entity.get("state") not in ("unavailable", "unknown")]
    is_open = [entity for entity in openings if entity["entity_id"] not in quiet and (house_watch._is_garage(entity) if silence.kind_of(entity) == "garage" else house_watch._is_opening(entity))]
    if is_open:
        names = [morning_run._name(entity) for entity in is_open]
        seen("openings", "todo", f"Close {', '.join(names[:2])}{f' and {len(names) - 2} more' if len(names) > 2 else ''}")
    elif unsure:
        seen("openings", "unsure", f"Check {', '.join(unsure[:2])}", "Not reporting, so the panel can't tell")
    elif openings:
        seen("openings", "ok", "Garage and outside doors closed")

    if kinds & {"rain", "storm", "snow", "ice"}:
        car_open = [entity for entity in states if house_watch._is_car(entity) and entity.get("state") == "on" and (entity.get("attributes") or {}).get("device_class") == "window"]
        if car_open:
            seen("car-windows", "todo", "Close the car's windows", ", ".join(morning_run._name(entity) for entity in car_open[:2]))
    if "freeze" in kinds:
        heating = [entity for entity in states if str(entity.get("entity_id", "")).startswith("climate.") and not house_watch._is_car(entity) and entity.get("state") not in ("unavailable", "unknown")]
        if heating:
            off = [entity for entity in heating if entity.get("state") in ("off", "cool", "fan_only", "dry")]
            seen("heating", "todo" if off else "ok", "Turn the heating on" if off else "Heating is on", ", ".join(morning_run._name(entity) for entity in off[:2]))
    trip = (plan or {}).get("departure") or {}
    if trip.get("level") is not None and kinds - {"rain", "wind"}:
        plugged, level = bool(trip.get("plugged")), round(trip["level"])
        seen("car", "ok" if plugged or level >= LOW_CHARGE else "todo", f"Car at {level}%" if plugged or level >= LOW_CHARGE else "Plug the car in",
             "Plugged in" if plugged else "" if level >= LOW_CHARGE else f"At {level}%, in case the power goes out")
    if "wind" in kinds and bins.get("enabled") and bins.get("pickupLabel") == "Tomorrow" and not bins.get("done"):
        seen("bins", "todo", "Leave the bins in until morning", "Pickup is tomorrow, and they would blow over")

    for row_id, (when, label, detail) in BY_HAND.items():
        if kinds & set(when):
            rows.append({"id": row_id, "status": "ok" if row_id in ticked else "todo", "label": label, "detail": detail, "byHand": True})
    order = {"todo": 0, "unsure": 1, "ok": 2}
    return sorted(rows, key=lambda row: order[row["status"]])


class PrepLog:
    """What has been ticked off and which warnings have gone out, both forgotten after the weather passes."""

    def __init__(self, path: Path, notify: Callable[[str, str], Awaitable[None]] | None = None) -> None:
        self._path, self._notify = path, notify

    def _load(self, now: float) -> dict[str, dict[str, float]]:
        try:
            raw = json.loads(self._path.read_text())
        except (OSError, ValueError):
            raw = {}
        raw = raw if isinstance(raw, dict) else {}
        return {part: {key: at for key, at in (raw.get(part) if isinstance(raw.get(part), dict) else {}).items() if isinstance(at, (int, float)) and now - at < KEEP_TICKS_S}
                for part in ("ticked", "told")}

    def ticked(self, now: float | None = None) -> set[str]:
        return set(self._load(now if now is not None else time.time())["ticked"])

    def tick(self, row_id: str, done: bool, now: float | None = None) -> None:
        moment = now if now is not None else time.time()
        data = self._load(moment)
        if done:
            data["ticked"][row_id] = moment
        else:
            data["ticked"].pop(row_id, None)
        write_text_atomic(self._path, json.dumps(data))

    async def tell(self, weather: list[dict[str, Any]], rows: list[dict[str, Any]], quiet: bool, now: float | None = None) -> None:
        """One note per kind of weather. While it stays in the forecast it is not repeated."""
        moment = now if now is not None else time.time()
        data = self._load(moment)
        if not weather:
            inbox.resolve("storm-prep")
            return
        # Told again only when it gets worse: a warning also covers the milder versions of itself.
        fresh = [item for item in weather if f"{item['kind']}:{item['severity']}" not in data["told"]]
        if quiet and fresh:
            return  # nobody ties down furniture at 3 am; it is told when Night ends
        for item in weather:
            for severity in SEVERITIES[: SEVERITIES.index(item["severity"]) + 1]:
                data["told"][f"{item['kind']}:{severity}"] = moment
        write_text_atomic(self._path, json.dumps(data))
        if not fresh:
            return
        todo = [row["label"] for row in rows if row["status"] != "ok"]
        title, message = fresh[0]["title"], ". ".join(todo[:3]) + ("." if todo else "")
        inbox.post("devices", title, message or "Everything on the list is done.", "warning", key="storm-prep", occurrence=str(round(moment)))
        if self._notify and any(item["severity"] == "critical" or (item["kind"] in PHONE_KINDS and item["severity"] != "info") for item in fresh):
            try:
                await self._notify(title, message or "Everything on the list is done.")
            except Exception:  # noqa: BLE001 - it is in the inbox either way
                logger.warning("Could not send the storm note", exc_info=True)

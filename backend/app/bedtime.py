"""The evening check: is the house ready for the night, and one button for what is not.

Shown from `SHOW_BEFORE` ahead of the household's night start until `SHOW_UNTIL`. Anything the panel
has no fresh reading for is "check by hand", never "fine". The button locks the house doors (also the
ones that are not reporting: locking a locked door does no harm), closes the garage, and switches off
lights and media that were left on. It never unlocks or opens anything.
"""

from __future__ import annotations

from datetime import datetime, time as clock_time, timedelta
from typing import Any

from . import house_watch, morning_run, silence

SHOW_BEFORE = timedelta(hours=2, minutes=30)
SHOW_UNTIL = clock_time(3, 0)
Entity = dict[str, Any]


def showing(local: datetime, night_start: clock_time) -> bool:
    start = (datetime.combine(local.date(), night_start) - SHOW_BEFORE).time()
    now = local.time()
    return now >= start or now < SHOW_UNTIL if start > SHOW_UNTIL else start <= now < SHOW_UNTIL


def _row(row_id: str, status: str, label: str, detail: str = "") -> dict[str, Any]:
    return {"id": row_id, "status": status, "label": label, "detail": detail}


def _some(names: list[str]) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def check(states: list[Entity], silent: list[dict[str, Any]], bins: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per question, each `ok`, `todo` or `unsure`."""
    quiet = {item["entityId"]: item for item in silent}
    rows: list[dict[str, Any]] = []

    def answer(row_id: str, group: list[Entity], bad: list[Entity], fine: str, wrong: str, kinds: tuple[str, ...]) -> None:
        unsure = [item["name"] for item in silent if item["kind"] in kinds]
        bad_names = [morning_run._name(entity) for entity in bad if entity["entity_id"] not in quiet]
        if bad_names:
            rows.append(_row(row_id, "todo", wrong.format(count=len(bad_names), s="" if len(bad_names) == 1 else "s"), _some(bad_names)))
        if unsure:
            rows.append(_row(f"{row_id}-unsure", "unsure", f"Check {_some(unsure)}", "Not reporting, so the panel can't tell"))
        elif group and not bad_names:
            rows.append(_row(row_id, "ok", fine))

    locks = [entity for entity in states if silence.kind_of(entity) == "lock" and not house_watch._is_car(entity) and entity.get("state") not in ("unavailable", "unknown")]
    answer("locks", locks, [entity for entity in locks if entity.get("state") != "locked"], "Doors locked", "{count} door{s} unlocked", ("lock",))
    garages = [entity for entity in states if silence.kind_of(entity) == "garage"]
    answer("garage", garages, [entity for entity in garages if house_watch._is_garage(entity)], "Garage closed", "Garage open", ("garage",))
    openings = [entity for entity in states if silence.kind_of(entity) == "door" and not silence.is_inside(entity) and entity.get("state") in ("on", "off")]
    answer("doors", openings, [entity for entity in openings if house_watch._is_opening(entity)], "Outside doors closed", "{count} outside door{s} or window{s} open", ("door",))

    left, _ = morning_run.left_behind(states)
    on = [item["label"].removesuffix(" on").removesuffix(" playing") for item in left if item["entityId"].startswith(("light.", "media_player."))]
    rows.append(_row("lights", "todo", f"{len(on)} left on", _some(on)) if on else _row("lights", "ok", "No lights left on", "Holiday, outdoor and night lights aren't counted"))
    if bins.get("enabled") and bins.get("pickupLabel") == "Tomorrow":
        kinds = " and ".join(bins.get("kinds") or [])
        rows.append(_row("bins", "ok", "Bins are out") if bins.get("done") else _row("bins", "todo", "Put the bins out", f"{kinds.capitalize()} tomorrow"))
    order = {"todo": 0, "unsure": 1, "ok": 2}
    return sorted(rows, key=lambda row: order[row["status"]])


def targets(states: list[Entity], silent: list[dict[str, Any]]) -> dict[tuple[str, str], list[str]]:
    """The service calls behind the button, worked out from live state."""
    quiet = {item["entityId"] for item in silent if item["reason"] != "unavailable"}
    calls: dict[tuple[str, str], list[str]] = {}
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        kind = silence.kind_of(entity)
        if kind == "lock" and not house_watch._is_car(entity) and (entity_id in quiet or entity.get("state") not in ("locked", "locking", "unavailable", "unknown")):
            calls.setdefault(("lock", "lock"), []).append(entity_id)
        elif kind == "garage" and entity.get("state") in ("open", "opening"):
            calls.setdefault(("cover", "close_cover"), []).append(entity_id)
    for domain, service, entity_id in morning_run.left_behind(states)[1]:
        if domain != "lock":
            calls.setdefault((domain, service), []).append(entity_id)
    return calls

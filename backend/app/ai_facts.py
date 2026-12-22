"""The numbers behind the AI review: what each part of the house did, this period against the last.

Everything the model is told is worked out here first, so the review page can show the real figures
beside the model's words and nothing on screen depends on the model doing arithmetic.

* **Readings and meters** (temperature, humidity, energy...) come from Home Assistant's long-term
  statistics, which reach back months.
* **Things that switch** (lights, doors, locks, motion...) only live in the recorder, which keeps
  about ten days. `DailyArchive` therefore saves each finished day's counts to `ai-daily.json`, and
  week-on-week and month-on-month comparisons for them fill in as that archive grows.

**Privacy.** This is the only data that leaves the house for the review, so it is an allowlist:
no people, phones, device trackers, cameras, calendars, addresses or entity ids. Names are passed
through `Redactor`, and each fact is known to the model only by a throwaway id such as `f12`.
"""

from __future__ import annotations

import json
import logging
import re
import statistics
import threading
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, Iterable

from .atomic import write_text_atomic

logger = logging.getLogger(__name__)

Point = tuple[float, str]

ARCHIVE_KEEP_DAYS = 120
RECORDER_DAYS = 9
MAX_SENSORS = 50
MAX_SWITCHING = 80
MAX_SNAPSHOT = 250
FROZEN_DAYS = 4
FROZEN_UNITS = ("°F", "°C", "%", "mph", "psi")
# A day that was mostly "unavailable" says nothing about how a device was used.
MAX_UNKNOWN_MIN = 360.0

WHOLE_HOME_HINTS = ("smarthub", "utility", "grid", "whole_home", "wholehome", "main_meter")
WHOLE_HOME_LABEL = "Whole-home electricity"

# Words that mark a person's own device: those entities are left out altogether.
_PERSONAL = re.compile(r"iphone|ipad|phone|macbook|laptop|(?:^|[_ .])watch(?:[_ .]|$)|airpods|geocoded|ssid|ip_address|gps|latitude|longitude|location", re.I)
_EMAIL = re.compile(r"\S+@\S+")
_MAC = re.compile(r"\b(?:[0-9a-f]{2}[:\-]){5}[0-9a-f]{2}\b", re.I)
_STREET = re.compile(
    r"\b\d{1,6}[ _]+(?:[a-z]+[ _]+){1,4}(?:street|st|road|rd|avenue|ave|trail|trl|lane|ln|drive|dr|court|ct|circle|cir|boulevard|blvd|way|place|pl|parkway|pkwy|terrace|ter)\b", re.I)
_LONG_NUMBER = re.compile(r"\d{4,}")
_HEX_ID = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{6,}\b", re.I)

_SENSOR_SKIP_CLASSES = {
    "battery", "voltage", "current", "signal_strength", "duration", "data_size", "timestamp", "enum", "wind_direction",
}
_SENSOR_SKIP_NAME = re.compile(r"yesterday|last[_ ]month|uptime|memory|loop[_ ]time|acceleration|tilt|cpu|disk|_errors?$|_failures?$|free[_ ]space|start[_ ]count|report[_ ]age", re.I)
_ON_STATES = {
    "light": {"on"}, "fan": {"on"}, "binary_sensor": {"on"}, "media_player": {"playing"},
    "lock": {"unlocked", "open"}, "cover": {"open", "opening"}, "vacuum": {"cleaning"}, "switch": {"on"},
}
_BINARY_CLASSES = {"door", "garage_door", "window", "opening", "motion", "occupancy", "moisture", "smoke", "gas"}
_VERBS = {
    "light": "turned on", "fan": "turned on", "switch": "turned on", "media_player": "started playing",
    "lock": "unlocked", "cover": "opened", "vacuum": "started cleaning",
    "door": "opened", "garage_door": "opened", "window": "opened", "opening": "opened",
    "motion": "saw movement", "occupancy": "saw movement", "moisture": "found water", "smoke": "alarmed", "gas": "alarmed",
}
_UNKNOWN = {"unavailable", "unknown", "", "None"}


def _attributes(entity: dict[str, Any]) -> dict[str, Any]:
    value = entity.get("attributes")
    return value if isinstance(value, dict) else {}


def _name(entity: dict[str, Any]) -> str:
    return str(_attributes(entity).get("friendly_name") or str(entity.get("entity_id", "")).split(".")[-1].replace("_", " "))


class Redactor:
    """Takes people, addresses and identifiers out of a device name."""

    def __init__(self, states: Iterable[dict[str, Any]]) -> None:
        names = {
            token
            for entity in states if str(entity.get("entity_id", "")).startswith("person.")
            for token in re.split(r"[^a-z]+", f"{_name(entity)} {str(entity['entity_id']).split('.')[1]}".lower())
            if len(token) >= 3
        }
        self._people = re.compile(rf"\b(?:{'|'.join(sorted(map(re.escape, names)))})(?:'?s)?\b", re.I) if names else None

    def personal(self, entity: dict[str, Any]) -> bool:
        text = f"{entity.get('entity_id', '')} {_name(entity)}".replace(".", " ")
        return bool(_PERSONAL.search(text) or (self._people and self._people.search(text.replace("_", " "))))

    def clean(self, text: str) -> str:
        for pattern in (_EMAIL, _MAC, _STREET, _HEX_ID, _LONG_NUMBER):
            text = pattern.sub(" ", text)
        if self._people:
            text = self._people.sub(" ", text)
        # "Refrigerator Refrigerator Door" -> "Refrigerator Door": HA repeats device names.
        words: list[str] = []
        for word in re.split(r"[\s_]+", text.strip(" -_.")):
            if word and (not words or words[-1].lower() != word.lower()):
                words.append(word)
        label = " ".join(words)[:60].strip()
        return label[:1].upper() + label[1:]


def _everyday(entity_id: str, registry: dict[str, Any]) -> bool:
    """Not a setting, a diagnostic, or something the household hid."""
    row = registry.get(entity_id)
    return not isinstance(row, dict) or not (row.get("category") or row.get("disabled") or row.get("hidden"))


def whole_home_meter(states: Iterable[dict[str, Any]], preferred: str | None) -> str | None:
    """The same choice the Energy page makes: the chosen meter, else the first that looks like a utility's."""
    ids = []
    for entity in states:
        entity_id = str(entity.get("entity_id", ""))
        if entity_id == preferred:
            return entity_id
        if entity_id.startswith("sensor.") and _attributes(entity).get("device_class") == "energy" and not re.search(r"_(today|yesterday|last_month)$", entity_id):
            if any(hint in f"{entity_id} {_name(entity)}".lower() for hint in WHOLE_HOME_HINTS):
                ids.append(entity_id)
    return min(ids) if ids else None


def pick_sensors(states: list[dict[str, Any]], registry: dict[str, Any], redactor: Redactor, meter: str | None) -> dict[str, dict[str, Any]]:
    """The readings and meters worth reviewing: entity id -> label, unit and how to read it."""
    picked: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    ordered = sorted(states, key=lambda entity: (entity.get("entity_id") != meter, _attributes(entity).get("device_class") is None))
    # A daily and a monthly counter for one appliance are the same electricity: keep the running total.
    ordered.sort(key=lambda entity: str(entity.get("entity_id", "")).endswith("_today"))
    for entity in ordered:
        entity_id = str(entity.get("entity_id", ""))
        attributes = _attributes(entity)
        state_class, unit = attributes.get("state_class"), attributes.get("unit_of_measurement")
        if not entity_id.startswith("sensor.") or state_class not in ("measurement", "total", "total_increasing") or not unit:
            continue
        if entity_id != meter and (
            attributes.get("device_class") in _SENSOR_SKIP_CLASSES or _SENSOR_SKIP_NAME.search(entity_id)
            or not _everyday(entity_id, registry) or redactor.personal(entity)
        ):
            continue
        counter = state_class != "measurement"
        label = WHOLE_HOME_LABEL if entity_id == meter else redactor.clean(_name(entity))
        if counter:
            label = re.sub(r"\s+(today|this month|monthly usage)$", "", label, flags=re.I)
        # Names repeat only in case and in a doubled device prefix; the first (best) one wins.
        key = re.sub(r"^\w+ (?=\w+ energy)", "", label.lower()) if attributes.get("device_class") == "energy" else label.lower()
        if not label or key in seen:
            continue
        seen.add(key)
        picked[entity_id] = {
            "label": label, "unit": "kWh" if unit == "Wh" else str(unit), "scale": 0.001 if unit == "Wh" else 1.0,
            "counter": counter, "monthly": bool(re.search(r"month", entity_id)),
        }
        if len(picked) >= MAX_SENSORS:
            break
    return picked


def pick_switching(states: list[dict[str, Any]], registry: dict[str, Any], redactor: Redactor) -> dict[str, dict[str, Any]]:
    """Lights, doors, locks, motion...: entity id -> label, which states count as on, and the verb."""
    picked: dict[str, dict[str, Any]] = {}
    for entity in sorted(states, key=lambda item: str(item.get("entity_id", ""))):
        entity_id = str(entity.get("entity_id", ""))
        domain = entity_id.split(".")[0]
        device_class = str(_attributes(entity).get("device_class") or "")
        # Lights that a schedule blinks all day (the Hatch's clock) would drown out everything people do.
        if re.search(r"clock_display|indicator", entity_id):
            continue
        if domain not in _ON_STATES or entity.get("state") in _UNKNOWN or not _everyday(entity_id, registry) or redactor.personal(entity):
            continue
        if domain == "binary_sensor" and device_class not in _BINARY_CLASSES:
            continue
        # Most switches are a device's settings ("child lock"); only outlets and wall switches count.
        if domain == "switch" and device_class not in ("outlet", "switch") and not re.search(r"plug|light|tree|lamp", entity_id):
            continue
        label = redactor.clean(_name(entity))
        if not label:
            continue
        picked[entity_id] = {
            "label": label, "on": _ON_STATES[domain], "always_on_is_normal": domain != "light" and device_class not in ("door", "garage_door", "window", "opening"), "verb": _VERBS[device_class if domain == "binary_sensor" else domain],
        }
        if len(picked) >= MAX_SWITCHING:
            break
    return picked


def day_counts(points: Iterable[Point], on_states: set[str], zone: tzinfo, today: date) -> dict[str, list[float]]:
    """Finished day -> [times switched on, minutes on]. Only days the device was reporting for."""
    ordered = sorted(points)
    if not ordered:
        return {}

    def midnight(day: date) -> float:
        return datetime.combine(day, datetime.min.time(), zone).timestamp()

    def day_of(moment: float) -> date:
        return datetime.fromtimestamp(moment, zone).date()

    first = day_of(ordered[0][0])
    days = [first + timedelta(days=offset) for offset in range((today - first).days)]
    count = {day: 0 for day in days}
    on_minutes = {day: 0.0 for day in days}
    known_minutes = {day: 0.0 for day in days}

    def spend(start: float, end: float, on: bool) -> None:
        while start < end:
            day = day_of(start)
            stop = min(end, midnight(day + timedelta(days=1)))
            if day in known_minutes:
                known_minutes[day] += (stop - start) / 60
                on_minutes[day] += (stop - start) / 60 if on else 0
            start = stop

    before: str | None = None  # the last real state: coming back online is not a switch-on
    for (moment, state), following in zip(ordered, [*(moment for moment, _ in ordered[1:]), midnight(today)]):
        if state in _UNKNOWN:
            continue
        on = state in on_states
        if on and before is not None and before not in on_states and day_of(moment) in count:
            count[day_of(moment)] += 1
        spend(moment, following, on)
        before = state
    return {
        day.isoformat(): [count[day], round(on_minutes[day], 1)]
        for day in days if (midnight(day + timedelta(days=1)) - midnight(day)) / 60 - known_minutes[day] <= MAX_UNKNOWN_MIN
    }


class DailyArchive:
    """Finished days of switching, kept past the recorder's ten days: {day: {entity: [count, minutes]}}."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self.days: dict[str, dict[str, list[float]]] = self._load()

    def _load(self) -> dict[str, dict[str, list[float]]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        days = raw.get("days") if isinstance(raw, dict) else None
        return {str(day): rows for day, rows in days.items() if isinstance(rows, dict)} if isinstance(days, dict) else {}

    def needs(self, today: date) -> bool:
        return (today - timedelta(days=1)).isoformat() not in self.days

    def merge(self, by_entity: dict[str, dict[str, list[float]]], today: date) -> None:
        with self._lock:
            for entity_id, days in by_entity.items():
                for day, counts in days.items():
                    self.days.setdefault(day, {})[entity_id] = counts
            # Even an empty yesterday is recorded, so a quiet house is not re-read every few minutes.
            self.days.setdefault((today - timedelta(days=1)).isoformat(), {})
            cutoff = (today - timedelta(days=ARCHIVE_KEEP_DAYS)).isoformat()
            self.days = {day: rows for day, rows in self.days.items() if day >= cutoff}
            try:
                write_text_atomic(self.path, json.dumps({"days": self.days}, separators=(",", ":")))
            except OSError as error:
                logger.warning("Could not save the daily archive: %s", error)

    def series(self, entity_id: str, part: int) -> dict[date, float]:
        return {date.fromisoformat(day): rows[entity_id][part] for day, rows in self.days.items() if entity_id in rows}


def statistic_days(rows: Iterable[dict[str, Any]], zone: tzinfo, spec: dict[str, Any]) -> dict[date, float]:
    """Day -> average reading, or amount used for a counter, from daily long-term statistics."""
    days: dict[date, float] = {}
    for row in rows:
        start, value = row.get("start"), row.get("change" if spec["counter"] else "mean")
        if not isinstance(start, (int, float)) or not isinstance(value, (int, float)) or (spec["counter"] and value < 0):
            continue
        day = datetime.fromtimestamp(start / 1000, zone).date()
        # A counter that restarts each month books odd amounts around the 1st (see fridge_trend).
        if spec["counter"] and spec.get("monthly") and (day.day == 1 or (day + timedelta(days=1)).day == 1):
            continue
        days[day] = value * spec["scale"]
    return days


def _round(value: float) -> float:
    return round(value) if abs(value) >= 100 else round(value, 1) if abs(value) >= 1 else round(value, 2)


def compare(days: dict[date, float], today: date, length: int) -> dict[str, Any] | None:
    """The last `length` finished days against the `length` before. A side with under half its days
    has no figure; without a current figure there is nothing to say."""
    def side(offset: int) -> list[float]:
        return [days[day] for back in range(offset + length, offset, -1) if (day := today - timedelta(days=back)) in days]

    need = (length + 1) // 2
    now, before = side(0), side(length)
    if len(now) < need:
        return None
    current = statistics.mean(now)
    previous = statistics.mean(before) if len(before) >= need else None
    change = None
    if previous is not None and abs(previous) > 1e-9:
        change = round((current - previous) / abs(previous) * 100)
    recent = [today - timedelta(days=back) for back in range(min(length, 30), 0, -1)]
    return {
        "current": _round(current), "previous": None if previous is None else _round(previous), "changePct": change,
        "daily": [None if day not in days else _round(days[day]) for day in recent],
        "daysCovered": len(now),
    }


DATA_RATE = re.compile(r"^([kKMGT]i?)?(B|b|bit|bits)/s$|^[kKMG]bps$")


def _in_words(name: str, unit: str) -> tuple[str, str]:
    """A reading's name and what it measures. A router's "download speed" is how much the house is
    pulling at the time, which is easily misread as how fast the line is."""
    if DATA_RATE.match(unit):
        return re.sub(r"\bspeed\b", "traffic", name, flags=re.IGNORECASE), "average traffic the house used, which says nothing about how fast the line is"
    return name, "average"


def _in_hours(row: dict[str, Any]) -> dict[str, Any]:
    if max(row["current"], row["previous"] or 0) < 90:
        return row
    hours = {key: None if row[key] is None else _round(row[key] / 60) for key in ("current", "previous")}
    return {**row, **hours, "daily": [None if value is None else _round(value / 60) for value in row["daily"]], "unit": "h/day"}


def build_facts(
    sensors: dict[str, dict[str, Any]], stats: dict[str, list[dict[str, Any]]],
    switching: dict[str, dict[str, Any]], archive: DailyArchive, zone: tzinfo, today: date, length: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entity_id, spec in sensors.items():
        result = compare(statistic_days(stats.get(entity_id, []), zone, spec), today, length)
        if result is None or (result["current"] == 0 and not result["previous"]):
            continue
        name, average = _in_words(spec["label"], spec["unit"])
        rows.append({
            "name": name, "measure": "used per day" if spec["counter"] else average, "unit": spec["unit"],
            "kind": "energy" if spec["unit"] == "kWh" else "reading", **result,
        })
    for entity_id, spec in switching.items():
        minutes = archive.series(entity_id, 1)
        # A plug that is simply always on (or a dead sensor holding "on") is not activity.
        if spec["always_on_is_normal"] and minutes and statistics.median(minutes.values()) >= 1435:
            continue
        for part, measure, unit in ((0, f"times {spec['verb']} per day", "/day"), (1, "time on or open per day", "min/day")):
            result = compare(archive.series(entity_id, part), today, length)
            if result is None or (result["current"] == 0 and not result["previous"]):
                continue
            row = {"name": spec["label"], "measure": measure, "unit": unit, "kind": "activity", **result}
            rows.append(_in_hours(row) if part == 1 else row)
    return [{"id": f"f{index}", **row} for index, row in enumerate(rows, 1)]


def split_frozen(sensors: dict[str, dict[str, Any]], stats: dict[str, list[dict[str, Any]]], zone: tzinfo, today: date) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Takes out readings that stopped moving, and says so in a note.

    A dead sensor keeps its last value for ever, and its average then "changes" against the week
    before. Reported as a trend that is simply false ("the attic is 17% colder"), so a temperature
    or humidity with the same daily average for `FROZEN_DAYS` finished days is not a fact at all.
    """
    live: dict[str, dict[str, Any]] = {}
    frozen: list[str] = []
    for entity_id, spec in sensors.items():
        days = statistic_days(stats.get(entity_id, []), zone, spec)
        recent = [days.get(today - timedelta(days=back)) for back in range(1, FROZEN_DAYS + 1)]
        if spec["unit"] in FROZEN_UNITS and None not in recent and len({round(value, 3) for value in recent if value is not None}) == 1:
            frozen.append(spec["label"])
        else:
            live[entity_id] = spec
    if not frozen:
        return live, []
    shown = ", ".join(frozen[:12]) + (f" and {len(frozen) - 12} more" if len(frozen) > 12 else "")
    return live, [f"{len(frozen)} readings have not moved at all for {FROZEN_DAYS} days or more, so they have probably stopped reporting: {shown}"
                  + (". So many at once points to one hub or integration, not to batteries" if len(frozen) >= 5 else "")]


def snapshot(states: list[dict[str, Any]], registry: dict[str, Any], redactor: Redactor) -> list[str]:
    """Every everyday device as "name: state", for the on-demand look at the whole house."""
    keep = {"light", "switch", "fan", "lock", "cover", "climate", "media_player", "vacuum", "binary_sensor", "sensor", "weather", "humidifier", "water_heater"}
    lines: list[str] = []
    seen: set[str] = set()
    for entity in sorted(states, key=lambda item: str(item.get("entity_id", ""))):
        entity_id, attributes = str(entity.get("entity_id", "")), _attributes(entity)
        domain, state = entity_id.split(".")[0], str(entity.get("state", ""))
        if domain not in keep or state in _UNKNOWN or not _everyday(entity_id, registry) or redactor.personal(entity):
            continue
        # Free text and timestamps can carry anything; numbers and short words cannot.
        if domain == "sensor" and not (attributes.get("unit_of_measurement") or attributes.get("device_class") == "enum"):
            continue
        if attributes.get("device_class") == "timestamp" or any(hint in entity_id for hint in WHOLE_HOME_HINTS):
            continue
        name = redactor.clean(_name(entity))
        unit = attributes.get("unit_of_measurement")
        if domain == "binary_sensor" and attributes.get("device_class") in ("door", "garage_door", "window", "opening"):
            state = "open" if state == "on" else "closed"
        line = f"{name}: {state[:40]}{f' {unit}' if unit else ''}"
        if name and line not in seen:
            seen.add(line)
            lines.append(line)
    return lines[:MAX_SNAPSHOT]

"""The weekday leaving-home card: what to wear, whether the car is ready, and what is still open.

Shown on weekday mornings from `BEFORE` ahead of the usual departure (learned in `departure.py`)
until 20 minutes after it. With no usual time yet it is shown over `DEFAULT_WINDOW`.
"""

from __future__ import annotations

from datetime import datetime, time as clock_time, timedelta
from typing import Any

from . import departure

BEFORE = timedelta(minutes=90)
DEFAULT_WINDOW = (clock_time(6, 30), clock_time(9, 30))
DAY_AHEAD_H = 10
RAIN_LIKELY = 40


def showing(local: datetime, usual_minute: int | None) -> bool:
    if local.weekday() >= 5:
        return False
    if usual_minute is None:
        return DEFAULT_WINDOW[0] <= local.time() < DEFAULT_WINDOW[1]
    leave = datetime.combine(local.date(), clock_time(usual_minute // 60, usual_minute % 60), local.tzinfo)
    return leave - BEFORE <= local <= leave + timedelta(minutes=departure.STILL_LEAVING_MIN)


def weather_row(forecast: dict[str, Any] | None, local: datetime, imperial: bool) -> dict[str, Any] | None:
    """The coldest it will feel and the rain chance until early evening."""
    hourly = (forecast or {}).get("hourly") or {}
    times = hourly.get("time") or []
    start, end = local.strftime("%Y-%m-%dT%H:00"), (local + timedelta(hours=DAY_AHEAD_H)).strftime("%Y-%m-%dT%H:00")
    keep = [index for index, stamp in enumerate(times) if start <= str(stamp) <= end]

    def values(key: str) -> list[float]:
        column = hourly.get(key) or []
        return [float(column[index]) for index in keep if index < len(column) and isinstance(column[index], (int, float))]

    feels = values("apparent_temperature") or values("temperature_2m")
    if not feels:
        return None
    show = (lambda c: round(c * 9 / 5 + 32)) if imperial else round
    rain = max(values("precipitation_probability"), default=0.0)
    advice = "Take an umbrella" if rain >= RAIN_LIKELY else "Coat weather" if feels[0] <= 7 else "Jacket weather" if feels[0] <= 15 else "No coat needed"
    parts = [f"Feels {show(feels[0])}° now, {show(max(feels))}° later"]
    if rain >= 10:
        parts.append(f"{round(rain)}% rain")
    return {"id": "weather", "status": "todo" if rain >= RAIN_LIKELY else "ok", "label": advice, "detail": " · ".join(parts)}


def car_row(plan: dict[str, Any] | None) -> dict[str, Any] | None:
    level = ((plan or {}).get("departure") or {}).get("level")
    if level is None:
        return None
    trip = plan["departure"]  # type: ignore[index]
    reach = f"about {trip['rangeAtDeparture']} mi electric" if trip.get("rangeAtDeparture") else ("Plugged in" if trip.get("plugged") else "Not plugged in")
    return {"id": "car", "status": "todo" if trip.get("needsPlug") else "ok", "label": f"Car at {round(level)}%", "detail": reach}


def rows(
    weather: dict[str, Any] | None, car: dict[str, Any] | None, bins: dict[str, Any],
    left_behind: list[dict[str, Any]], silent: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    result = [row for row in (weather, car) if row]
    if bins.get("enabled") and bins.get("pickupLabel") == "Today":
        result.append({"id": "bins", "status": "ok" if bins.get("done") else "todo", "label": "Bins are out" if bins.get("done") else "Bins to the curb",
                       "detail": f"{' and '.join(bins.get('kinds') or []).capitalize()} pickup today"})
    quiet = {item["entityId"] for item in silent}
    left = [str(item["label"]) for item in left_behind if item["entityId"] not in quiet]
    if left:
        result.append({"id": "left", "status": "todo", "label": f"{len(left)} open or on", "detail": ", ".join(left[:3]) + (f" and {len(left) - 3} more" if len(left) > 3 else "")})
    unsure = [str(item["name"]) for item in silent if item["kind"] in ("lock", "garage", "door")]
    if unsure:
        result.append({"id": "unsure", "status": "unsure", "label": f"Check {', '.join(unsure[:2])}{f' and {len(unsure) - 2} more' if len(unsure) > 2 else ''}", "detail": "Not reporting, so the panel can't tell"})
    if not left and not unsure:
        result.append({"id": "left", "status": "ok", "label": "House is closed up", "detail": "Nothing open or left on"})
    order = {"todo": 0, "unsure": 1, "ok": 2}
    return sorted(result, key=lambda row: order[row["status"]])

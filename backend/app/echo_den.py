"""The den's desk display (an Echo Show at `/echo-den`): what is worth a glance right now.

One read-only answer holds everything the small screen needs, so a slow device makes one request a
minute instead of a dozen. The clock, the den's own climate and any alert are always on screen; the
`cards` take turns. A card is only made when it has something to say, so the set changes through
the day: when you usually leave shows in the morning, daylight in the afternoon.

A card is `{id, topic, value, unit, title, detail, tone, bars, usual}`: a big value (or none), a
line saying what it means, and optionally a few days of bars.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

MILES_PER_KM = 0.621371


def card(card_id: str, topic: str, title: str, *, value: Any = None, unit: str = "", detail: str = "", tone: str = "plain",
         bars: list[float] | None = None, usual: float | None = None) -> dict[str, Any]:
    return {"id": card_id, "topic": topic, "value": None if value is None else str(value), "unit": unit, "title": title,
            "detail": detail, "tone": tone, "bars": bars, "usual": usual}


def number(entity: dict[str, Any] | None) -> float | None:
    try:
        return float((entity or {}).get("state"))
    except (TypeError, ValueError):
        return None


def sky(code: Any) -> str:
    """A short word for a WMO weather code."""
    if not isinstance(code, (int, float)):
        return ""
    for limit, word in ((0, "Clear"), (2, "Partly cloudy"), (3, "Cloudy"), (48, "Fog"), (57, "Drizzle"), (67, "Rain"), (77, "Snow"), (82, "Showers"), (86, "Snow showers"), (99, "Thunderstorms")):
        if code <= limit:
            return word
    return ""


def alerts(states: list[dict[str, Any]], open_long: list[dict[str, Any]], silent: list[dict[str, Any]] | None = None) -> list[str]:
    """What should not wait its turn: water, an unlocked door, something left open."""
    found = []
    for entity in states:
        attributes, entity_id = entity.get("attributes") or {}, str(entity.get("entity_id", ""))
        name = str(attributes.get("friendly_name") or entity_id)
        if entity_id.startswith("binary_sensor.") and entity.get("state") == "on" and attributes.get("device_class") in ("moisture", "smoke", "gas"):
            found.append(f"{name}: {'water found' if attributes['device_class'] == 'moisture' else 'alarm'}")
    found += [f"{item['name']} open for {duration(item['seconds'])}" for item in open_long]
    found += [f"{item['name']} lock not reporting" for item in silent or [] if item["kind"] == "lock"]
    return found[:3]


def leaving_card(morning: dict[str, Any] | None) -> list[dict[str, Any]]:
    """What is still to do before the usual weekday departure; nothing at any other time."""
    if not morning or not morning.get("show"):
        return []
    waiting = [str(item["label"]) for item in morning["rows"] if item["status"] != "ok"]
    weather = next((str(item["detail"]) for item in morning["rows"] if item["id"] == "weather"), "")
    return [card("leaving", "Before you leave", waiting[0] if waiting else "Ready to go", detail=" · ".join([*waiting[1:3], weather]).strip(" ·"), tone="warn" if waiting else "plain")]


def storm_card(prep: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not prep or not prep.get("show"):
        return []
    waiting = [str(row["label"]) for row in prep["rows"] if row["status"] != "ok"]
    return [card("storm", "Storm prep", prep["weather"][0]["title"], detail=" · ".join(waiting[:2]) if waiting else "Everything on the list is done", tone="warn" if waiting else "plain")]


def laundry_cards(washing: dict[str, Any] | None) -> list[dict[str, Any]]:
    """A machine that is running or waiting to be emptied; nothing while both are off."""
    return [card(f"laundry-{index}", "Laundry", f"{item['name']} is done" if item["status"] == "waiting" else f"{item['name']} is running", detail=item["detail"], tone="warn" if item["late"] else "plain")
            for index, item in enumerate((washing or {}).get("machines", [])) if item["status"] != "idle"]


def duration(seconds: float) -> str:
    hours = seconds / 3600
    if hours >= 36:
        return f"{round(hours / 24)} days"
    if hours >= 1.5:
        return f"{round(hours)} hours"
    return f"{max(1, round(seconds / 60))} min"


def review_cards(report: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The latest AI review, one observation per card, with the first cited figure as the value."""
    if not report:
        return []
    cards = []
    for index, item in enumerate(report["observations"][:3]):
        fact = report["facts"].get(item["facts"][0]) if item["facts"] else None
        change = (fact or {}).get("changePct")
        value = f"{'+' if change > 0 else '−'}{abs(change)}" if change and abs(change) < 1000 else None
        cards.append(card(f"review-{index}", "This month" if report["kind"] == "month" else "This week", item["title"], value=value,
                          unit="%" if value else "", detail=item["detail"], tone="warn" if item["tone"] == "problem" else "plain"))
    return cards


def aircraft_card(aircraft: dict[str, Any] | None, imperial: bool) -> dict[str, Any] | None:
    if not aircraft or aircraft.get("onGround") or not isinstance(aircraft.get("distanceKm"), (int, float)) or aircraft["distanceKm"] > 25:
        return None
    distance = aircraft["distanceKm"] * (MILES_PER_KM if imperial else 1)
    where = aircraft.get("toCity") or aircraft.get("toCode")
    came = aircraft.get("fromCity") or aircraft.get("fromCode")
    title = f"{came} to {where}" if came and where else f"Heading to {where}" if where else aircraft.get("airline") or "Passing by"
    parts = [str(aircraft.get("airline") or "") if where or came else "", f"{distance:.0f} {'miles' if imperial else 'km'} away"]
    if aircraft.get("altitudeFt"):
        parts.append(f"{aircraft['altitudeFt']:,.0f} ft up")
    return card("aircraft", "Overhead", title, value=aircraft.get("callsign") or "Plane", detail=" · ".join(part for part in parts if part))


def build_cards(
    now: datetime, *, today: dict[str, Any] | None = None, tomorrow: dict[str, Any] | None = None, leave: dict[str, Any] | None = None,
    fridge: dict[str, Any] | None = None, energy: list[float] | None = None, ads: tuple[float, float] | None = None,
    bins: dict[str, Any] | None = None, report: dict[str, Any] | None = None, aircraft: dict[str, Any] | None = None, imperial: bool = True,
) -> list[dict[str, Any]]:
    """Every card with something to say now, in the order they are shown."""
    cards: list[dict[str, Any] | None] = []
    departure = (leave or {}).get("departure") or {}
    if departure.get("time") and departure.get("day") == "today" and 0 <= (departure.get("hoursAway") or -1) <= 4:
        feels = departure.get("feelsLike")
        cards.append(card("leave", "Usual departure", "When the car usually leaves", value=departure["time"],
                          detail=f"It will feel like {feels}{departure.get('temperatureUnit', '°')} out" if feels is not None else ""))
    if bins and not bins.get("done") and bins.get("title"):
        cards.append(card("bins", "Bins", bins["title"], detail=bins.get("message") or "", tone="warn"))
    cards += review_cards(report)
    if tomorrow and now.hour >= 14 and tomorrow.get("high"):
        rain = tomorrow.get("rainChance")
        cards.append(card("tomorrow", "Tomorrow", sky(tomorrow.get("weatherCode")) or "Forecast", value=tomorrow["high"],
                          detail=f"Low {tomorrow['low']}" + (f" · {rain:.0f}% chance of rain" if rain else "")))
    elif today and today.get("high") and now.hour < 14:
        rain = today.get("rainChance")
        cards.append(card("today", "Today", sky(today.get("weatherCode")) or "Forecast", value=today["high"],
                          detail=f"Low {today['low']}" + (f" · {rain:.0f}% chance of rain" if rain else "")))
    if today and today.get("sunset") and 11 <= now.hour < 18:
        cards.append(card("sunset", "Daylight", "Sunset today", value=today["sunset"], detail=today.get("daylightChange") or ""))
    if energy and len(energy) >= 4:
        latest, usual = energy[-1], sum(energy[:-1]) / len(energy[:-1])
        change = round((latest - usual) / usual * 100) if usual else 0
        title = "About the usual" if abs(change) < 8 else f"{abs(change)}% {'more' if change > 0 else 'less'} than usual"
        cards.append(card("energy", "Electricity, latest day", title, value=round(latest), unit="kWh", detail=f"Usually around {round(usual)} kWh",
                          tone="warn" if change >= 25 else "plain", bars=energy, usual=round(usual, 1)))
    if fridge and fridge.get("today"):
        usual = fridge.get("usual")
        cards.append(card("fridge", "Fridge door", "times opened today", value=fridge["today"], detail=f"{round(usual)} on a usual day" if usual else "",
                          bars=[day["count"] for day in fridge["perDay"]], usual=usual))
    if ads and ads[0] > 0:
        cards.append(card("ads", "AdGuard", "ads and trackers blocked in the last day", value=f"{ads[1]:,.0f}", detail=f"{ads[1] / ads[0] * 100:.0f}% of everything the house looked up"))
    cards.append(aircraft_card(aircraft, imperial))
    return [item for item in cards if item is not None]

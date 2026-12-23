"""The den display's picture cards: the car, the house, the thermostat and whatever is running.

A picture card is an ordinary echo_den card with a `scene` on top: which drawing (or the household's
own picture), the light behind it, and how the drawing should stand. The words always say the same
as the light. A `meter` is a level in percent with the level it is heading for.
"""

from __future__ import annotations

import re
from typing import Any

from .echo_den import MILES_PER_KM, card, number
from .silence import INSIDE_TERMS, UNSURE_KINDS

Entity = dict[str, Any]
CAR = re.compile(r"volvo|vehicle|\bcar\b", re.I)
APPLIANCE = re.compile(r"refrigerat|fridge|freezer|washer|dryer|dishwasher|oven|microwave", re.I)
INSIDE = re.compile("|".join(INSIDE_TERMS), re.I)
FRONT = re.compile(r"front|main[ _]door|entry", re.I)
GARAGE = re.compile(r"garage|ratgdo", re.I)
DOORS = ("door", "garage_door", "window", "opening")
LOW_BATTERY = 20


def scene(art: str, light: str = "off", *, active: bool = False, **shown: Any) -> dict[str, Any]:
    return {"art": art, "light": light, "active": active, "shown": shown, "picture": None}


def _said(entity: Entity) -> str:
    return f"{entity.get('entity_id')} {(entity.get('attributes') or {}).get('friendly_name', '')}"


def _name(entity: Entity) -> str:
    return str((entity.get("attributes") or {}).get("friendly_name") or entity.get("entity_id"))


def _live(entity: Entity | None) -> str | None:
    state = str((entity or {}).get("state", ""))
    return None if state in ("", "unknown", "unavailable", "none") else state


def _names(names: list[str]) -> str:
    return ", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2 else "")


def _minutes(value: float) -> str:
    hours, minutes = divmod(round(value), 60)
    return f"{hours} h {minutes} min" if hours and minutes else f"{hours} h" if hours else f"{minutes} min"


def car_card(by_id: dict[str, Entity], imperial: bool = True) -> dict[str, Any] | None:
    """The car's charge. Nothing while the car reports nothing, so an old level never looks live."""
    found = next((key for key in by_id if key.startswith("sensor.") and key.endswith("_charging_connection_status")), None)
    if not found:
        return None
    base = found[len("sensor."):-len("_charging_connection_status")]

    def read(suffix: str) -> Entity | None:
        return by_id.get(f"sensor.{base}_{suffix}")

    level = number(read("battery"))
    if level is None or _live(read("car_connection")) not in (None, "available"):
        return None
    status, plug = _live(read("charging_status")), _live(found and by_id[found])
    charging, fault = status == "charging", status == "error" or plug == "fault"
    plugged, target = plug == "connected", number(read("target_battery_charge_level"))
    left, reach = number(read("estimated_charging_time")), read("distance_to_empty_battery")
    unlocked = _live(by_id.get(f"lock.{base}_lock")) == "unlocked"
    low = level < LOW_BATTERY and not plugged and not charging

    title = ("Charging problem" if fault else "Charging" if charging
             else "Fully charged" if status == "done" else "Plugged in, not charging" if plugged else "Low, not plugged in" if low else "Not plugged in")
    details = [f"{_minutes(left)} left"] if charging and left and not fault else []
    if (miles := number(reach)) is not None:
        unit = str((reach or {}).get("attributes", {}).get("unit_of_measurement") or "")
        if imperial and unit == "km":
            miles, unit = miles * MILES_PER_KM, "mi"
        details.append(f"{miles:.0f} {'miles' if unit == 'mi' else unit}".strip())
    if charging and target and target < 100:
        details.append(f"stops at {target:.0f}%")
    if unlocked:
        details.append("unlocked")
    made = card("car", "Car", title, value=round(level), unit="%", detail=" · ".join(details), tone="warn" if fault or low else "plain")
    light = "danger" if fault else "good" if charging else "warn" if low else "off"
    return made | {"meter": {"percent": max(0, min(100, level)), "target": target}, "scene": scene("car", light, active=charging and not fault)}


def climate_card(by_id: dict[str, Entity]) -> dict[str, Any] | None:
    thermostat = next((entity for key, entity in by_id.items() if key.startswith("climate.") and _live(entity) and (entity.get("attributes") or {}).get("current_temperature") is not None), None)
    if thermostat is None:
        return None
    attributes = thermostat["attributes"]
    action, target = str(attributes.get("hvac_action") or ""), attributes.get("temperature")
    heating, cooling = action in ("heating", "preheating"), action == "cooling"
    to = f" to {target:.0f}°" if isinstance(target, (int, float)) else ""
    title = f"Heating{to}" if heating else f"Cooling{to}" if cooling else "Off" if thermostat["state"] == "off" else f"Set{to}, resting" if to else "Resting"
    humidity = attributes.get("current_humidity")
    made = card("climate", "Thermostat", title, value=f"{float(attributes['current_temperature']):.0f}°", detail=f"Humidity {humidity:.0f}%" if isinstance(humidity, (int, float)) else "")
    return made | {"scene": scene("house", "heat" if heating else "cool" if cooling else "off", active=heating or cooling, windows="warm" if heating else "cool" if cooling else "dark")}


def house_card(by_id: dict[str, Entity], silent: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """Doors, locks and garage; `silent` is None when that check failed, and then nothing is claimed."""
    if silent is None:
        return None
    house = [entity for entity in by_id.values() if not CAR.search(_said(entity))]

    def of(domain: str) -> list[Entity]:
        return [entity for entity in house if str(entity.get("entity_id")).startswith(f"{domain}.")]

    def kind(entity: Entity) -> str:
        return str((entity.get("attributes") or {}).get("device_class") or "")

    locks = [entity for entity in of("lock") if _live(entity)]
    unlocked = [entity for entity in locks if entity["state"] in ("unlocked", "open", "jammed")]
    covers = [entity for entity in of("cover") if entity["state"] in ("open", "opening", "closing") and (GARAGE.search(_said(entity)) or kind(entity) in DOORS)]
    doors = [entity for entity in of("binary_sensor") if entity["state"] == "on" and kind(entity) in DOORS and not APPLIANCE.search(_said(entity)) and not INSIDE.search(_said(entity))]
    unsure = [item for item in silent if item["kind"] in UNSURE_KINDS]
    lights = [entity for entity in of("light") if entity["state"] == "on"]
    if not locks and not covers and not doors:
        return None

    opened = [*covers, *doors]
    if opened or unlocked:
        title = " · ".join(part for part in (f"{len(opened)} open" if opened else "", f"{len(unlocked)} unlocked" if unlocked else "") if part)
        detail, light = _names([_name(entity) for entity in [*opened, *unlocked]]), "danger"
    elif unsure:
        title, detail, light = f"Check {len(unsure)} door{'' if len(unsure) == 1 else 's'}", f"{_names([str(item['name']) for item in unsure])} not reporting", "warn"
    else:
        title, detail, light = "Closed and locked", f"{len(locks)} lock{'' if len(locks) == 1 else 's'} · garage and doors closed", "off"
    front = any(FRONT.search(_said(entity)) for entity in doors)
    shown = {
        "garage": "open" if any(GARAGE.search(_said(entity)) for entity in covers) else "closed",
        "door": "open" if front else "unsure" if any(FRONT.search(f"{item.get('entityId')} {item['name']}") for item in unsure) else "closed",
        "windows": "lit" if lights else "dark",
        "yard": any(entity["state"] == "on" and re.search("landscape|garden|outdoor", _said(entity), re.I) for entity in [*of("light"), *of("switch")]),
    }
    return card("house", "House", title, detail=detail, tone="plain" if light == "off" else "warn") | {"scene": scene("house", light, **shown)}


def laundry_scenes(cards: list[dict[str, Any]], washing: dict[str, Any] | None) -> list[dict[str, Any]]:
    machines = (washing or {}).get("machines", [])
    state = {item["kind"]: item["status"] for item in machines}
    light = "warn" if any(item["late"] for item in machines) else "good" if "waiting" in state.values() else "cool"
    shown = scene("laundry", light, active="running" in state.values(), washer=state.get("washer", "idle"), dryer=state.get("dryer", "idle"))
    return [item | {"scene": shown} for item in cards]


def vacuum_card(by_id: dict[str, Entity]) -> dict[str, Any] | None:
    """Only while the robot is out, or stuck."""
    vacuum = next((entity for key, entity in by_id.items() if key.startswith("vacuum.") and entity.get("state") in ("cleaning", "returning", "error")), None)
    if vacuum is None:
        return None
    base = str(vacuum["entity_id"])[len("vacuum."):]
    stuck, cleaning = vacuum["state"] == "error", vacuum["state"] == "cleaning"
    done, room = number(by_id.get(f"sensor.{base}_cleaning_progress")), _live(by_id.get(f"sensor.{base}_current_room"))
    made = card("vacuum", "Vacuum", "Needs a hand" if stuck else "Cleaning" if cleaning else "Going back to its dock", detail=f"In {room}" if room and room[0].isupper() else "",
                value=round(done) if cleaning and done else None, unit="%" if cleaning and done else "", tone="warn" if stuck else "plain")
    return made | {"scene": scene("vacuum", "danger" if stuck else "good", active=cleaning, cleaning=cleaning)}


def media_card(by_id: dict[str, Entity]) -> dict[str, Any] | None:
    """What is playing, in the light of its own cover. The Hatch's sleep sounds are not media."""
    for key, entity in by_id.items():
        attributes = entity.get("attributes") or {}
        if key.startswith("media_player.") and entity.get("state") == "playing" and "hatch" not in key and attributes.get("media_title") and attributes.get("entity_picture"):
            who = attributes.get("media_artist") or attributes.get("media_series_title") or ""
            return card("media", "Now playing", str(attributes["media_title"])[:70], detail=" · ".join(str(part) for part in (who, _name(entity)) if part)) | {"scene": scene("cover", entity=key)}
    return None


def night_light_card(by_id: dict[str, Entity]) -> dict[str, Any] | None:
    light = next((entity for key, entity in by_id.items() if re.match(r"light\.\w*hatch\w*_night_light$", key) and entity.get("state") == "on"), None)
    if light is None:
        return None
    attributes = light.get("attributes") or {}
    colour = attributes.get("rgb_color")
    glow = "#%02x%02x%02x" % tuple(int(part) for part in colour) if isinstance(colour, (list, tuple)) and len(colour) == 3 else "#ffe3b0"
    percent = round(float(attributes.get("brightness") or 0) / 255 * 100)
    return card("hatch", "Hatch", "Night light is on", detail=f"{percent}% bright" if percent else "") | {"scene": scene("hatch", glow=glow)}


def with_pictures(cards: list[dict[str, Any] | None], pictures: dict[str, Any]) -> list[dict[str, Any]]:
    """The household's own picture wherever there is one. A car with no picture keeps its words only."""
    ready = []
    for item in cards:
        if item is None:
            continue
        shown = item["scene"]
        slot = "climate" if item["id"] == "climate" else shown["art"]
        own = pictures.get(slot)
        if own:
            item = item | {"scene": shown | {"picture": {"slot": slot, "version": own["version"], "cutout": own["cutout"]}}}
        elif shown["art"] == "car":
            item = item | {"scene": None}
        ready.append(item)
    return ready


def in_turn(first: list[dict[str, Any]], pictures: list[dict[str, Any]], words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Whatever cannot wait, then picture and word cards alternately, so neither kind is far away."""
    mixed = []
    for index in range(max(len(pictures), len(words))):
        mixed += pictures[index:index + 1] + words[index:index + 1]
    return first + mixed

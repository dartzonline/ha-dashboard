"""The den's desk display: which cards are made, and when."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app import echo_den

ZONE = ZoneInfo("America/Chicago")
TODAY = {"high": "68°F", "low": "59°F", "weatherCode": 45, "rainChance": 4.0, "sunset": "5:33 pm", "daylightChange": "1 min more"}
TOMORROW = {"high": "70°F", "low": "50°F", "weatherCode": 61, "rainChance": 80.0}


def at(hour: int) -> datetime:
    return datetime(2026, 12, 21, hour, 0, tzinfo=ZONE)


def ids(*args, **kwargs) -> list[str]:
    return [card["id"] for card in echo_den.build_cards(*args, **kwargs)]


def test_the_set_follows_the_day():
    leave = {"departure": {"time": "8:37 am", "day": "today", "hoursAway": 1.5, "feelsLike": 58, "temperatureUnit": "°F"}}
    assert ids(at(7), today=TODAY, tomorrow=TOMORROW, leave=leave) == ["leave", "today"]
    assert ids(at(15), today=TODAY, tomorrow=TOMORROW) == ["tomorrow", "sunset"]
    assert ids(at(21), today=TODAY, tomorrow=TOMORROW, leave={"departure": {"time": "8:37 am", "day": "tomorrow", "hoursAway": 11}}) == ["tomorrow"]


def test_nothing_to_say_makes_no_card():
    assert ids(at(21)) == []
    assert ids(at(21), fridge={"today": 0, "perDay": []}, energy=[1, 2], ads=(0, 0), bins={"title": None}, aircraft={"onGround": True}) == []


def test_energy_says_how_unusual_the_day_was():
    [energy] = echo_den.build_cards(at(20), energy=[50, 50, 50, 50, 75])
    assert (energy["value"], energy["title"], energy["tone"]) == ("75", "50% more than usual", "warn")
    [energy] = echo_den.build_cards(at(20), energy=[50, 50, 50, 50, 51])
    assert energy["title"] == "About the usual" and energy["tone"] == "plain"


def test_review_observations_become_cards():
    fact = {"changePct": -23, "daily": [None, 5, 6], "kind": "activity"}
    report = {"kind": "week", "facts": {"f1": fact}, "observations": [{"title": "Calmer", "detail": "Less.", "tone": "problem", "facts": ["f1"]}]}
    [review] = echo_den.build_cards(at(20), report=report)
    assert (review["value"], review["unit"], review["tone"]) == ("−23", "%", "warn")


def test_only_a_plane_close_enough_to_look_up_for():
    plane = {"callsign": "SWA1", "airline": "Southwest", "toCity": "Austin", "distanceKm": 18.6, "altitudeFt": 7250, "onGround": False}
    [seen] = echo_den.build_cards(at(20), aircraft=plane)
    assert seen["title"] == "Heading to Austin" and seen["detail"] == "Southwest · 12 miles away · 7,250 ft up"
    assert ids(at(20), aircraft={**plane, "distanceKm": 60}) == []


def test_alerts_put_water_first():
    leak = {"entity_id": "binary_sensor.leak", "state": "on", "attributes": {"device_class": "moisture", "friendly_name": "Sink"}}
    assert echo_den.alerts([leak], [{"name": "Media Door", "seconds": 174762}]) == ["Sink: water found", "Media Door open for 2 days"]

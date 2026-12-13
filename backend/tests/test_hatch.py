import asyncio
from datetime import datetime

from app import hatch, house_watch

NIGHT = "light.bedroom_hatch_1_night_light"
CLOCK = "light.bedroom_hatch_1_clock_display"


class House:
    def __init__(self, overrides=None):
        self.states = {NIGHT: {"entity_id": NIGHT, "state": "off", "attributes": {}},
                       CLOCK: {"entity_id": CLOCK, "state": "on", "attributes": {}}}
        self.calls: list[tuple[str, str]] = []
        self.overrides = overrides or {}
        self.keeper = hatch.HatchKeeper(self.get_states, self.call, None, lambda: self.overrides)

    async def get_states(self):
        return list(self.states.values())

    async def call(self, domain, service, data):
        entity = self.states[data["entity_id"]]
        self.calls.append((service, data["entity_id"]))
        entity["state"] = "on" if service == "turn_on" else "off"
        if "rgbw_color" in data:
            entity["attributes"] = {"rgbw_color": data["rgbw_color"]}

    def minute(self, hour, minute=0):
        self.calls.clear()
        asyncio.run(self.keeper.start_of_minute(datetime(2026, 12, 13, hour, minute)))
        asyncio.run(self.keeper.end_of_blink())
        return self.calls


def test_night_holds_red_and_blinks_the_clock():
    house = House()
    assert house.minute(23) == [("turn_on", NIGHT), ("turn_on", CLOCK), ("turn_off", CLOCK)]
    assert house.states[NIGHT]["attributes"]["rgbw_color"] == hatch.RED
    assert house.minute(2) == [("turn_on", CLOCK), ("turn_off", CLOCK)]
    house.states[NIGHT]["state"] = "off"
    assert ("turn_on", NIGHT) in house.minute(3)


def test_day_window_blinks_the_clock_and_leaves_the_night_light():
    assert House().minute(11) == [("turn_on", CLOCK), ("turn_off", CLOCK)]


def test_between_windows_the_clock_is_kept_off():
    house = House()
    assert house.minute(8) == [("turn_off", CLOCK)]
    assert house.minute(8, 1) == []
    house.states[CLOCK]["state"] = "on"
    assert house.minute(9) == [("turn_off", CLOCK)]
    house.minute(16, 59)
    assert house.minute(17) == []


def test_morning_ends_the_night_light_and_restores_the_clock():
    house = House()
    house.minute(6, 59)
    assert house.minute(7) == [("turn_off", NIGHT)]


def test_turning_the_schedule_off_restores_the_clock():
    house = House()
    house.minute(23)
    house.overrides = {"hatchSchedule": {"enabled": False}}
    assert house.minute(23, 1) == [("turn_off", NIGHT), ("turn_on", CLOCK)]


def test_house_watch_never_switches_the_hatch_off():
    states = [{"entity_id": entity_id, "state": "on", "last_changed": "2026-12-01T00:00:00+00:00", "attributes": {}}
              for entity_id in (NIGHT, CLOCK)]
    now = datetime.fromisoformat("2026-12-13T00:00:00+00:00").timestamp()
    assert house_watch.due_actions(states, now) == []

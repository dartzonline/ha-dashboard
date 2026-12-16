import asyncio
import random
from datetime import datetime

from app import modes

PHONE = "device_tracker.iphone"


def row(entity_id, state, **attributes):
    return {"entity_id": entity_id, "state": state, "attributes": attributes}


class House:
    def __init__(self, tmp_path, **raw):
        self.calls = []
        self.routines = 0
        self.settings = modes.settings_from_overrides({"homeModes": raw})
        self.keeper = modes.ModeKeeper(tmp_path / "modes.json", self.call, self.routine, random.Random(1))
        self.states = [row(PHONE, "home"), row("lock.front", "unlocked"), row("light.kitchen", "on"), row("light.hatch_x_night_light", "on")]

    async def call(self, domain, service, data):
        self.calls.append(f"{domain}.{service} {data['entity_id']}")

    async def routine(self):
        self.routines += 1

    def tick(self, hour, minute=0, moment=0.0):
        asyncio.run(self.keeper.tick(self.states, datetime(2026, 12, 15, hour, minute), moment, self.settings))
        return self.keeper.state()["mode"]


def test_night_by_the_clock_and_never_on_the_first_look(tmp_path):
    house = House(tmp_path)
    assert house.tick(23) == "home"  # first look after a start: nothing is overridden
    assert house.tick(23, 1) == "night"
    assert house.tick(7) == "home"


def test_away_after_every_phone_has_gone_then_home_on_arrival(tmp_path):
    house = House(tmp_path, phones=[PHONE], awayAfterMinutes=15)
    house.tick(12, moment=0)
    house.states[0] = row(PHONE, "not_home")
    assert house.tick(12, 10, moment=600) == "home"
    assert house.tick(12, 16, moment=960) == "away"
    assert house.calls == ["lock.lock lock.front", "light.turn_off light.kitchen"]  # never the Hatch
    house.states[0] = row(PHONE, "home")
    assert house.tick(13, moment=1000) == "home"


def test_no_phones_means_no_automatic_away(tmp_path):
    house = House(tmp_path)
    house.states[0] = row(PHONE, "not_home")
    house.tick(12, moment=0)
    assert house.tick(14, moment=99_999) == "home"


def test_hand_picked_mode_holds_until_the_automatic_choice_moves(tmp_path):
    house = House(tmp_path)
    house.tick(12)
    asyncio.run(house.keeper.set_mode("night", house.states, house.settings, manual=True))
    assert house.tick(12, 5) == "night"
    assert house.tick(22, 30) == "night"
    assert house.tick(6, 30) == "home"


def test_guest_and_vacation_hold_and_the_night_routine_is_opt_in(tmp_path):
    house = House(tmp_path, actions={"night": {"nightRoutine": True}})
    house.tick(12)
    asyncio.run(house.keeper.set_mode("guest", house.states, house.settings, manual=True))
    assert house.tick(23) == "guest"
    asyncio.run(house.keeper.set_mode("home", house.states, house.settings, manual=True))
    assert house.tick(23, 1) == "home"  # picked by hand: holds while night carries on
    house.tick(7)
    assert house.tick(22, 30) == "night" and house.routines == 1


def test_vacation_moves_lights_in_the_evening_and_ends_at_eleven(tmp_path):
    house = House(tmp_path, vacationLights=["light.kitchen"])
    house.states.append(row("sun.sun", "below_horizon"))
    asyncio.run(house.keeper.set_mode("vacation", house.states, house.settings, manual=True))
    house.calls.clear()
    house.states[2] = row("light.kitchen", "off")
    for minute in range(120):
        house.tick(19 + minute // 60, minute % 60)
    assert any(call.endswith("light.kitchen") for call in house.calls)
    house.states[2] = row("light.kitchen", "on")
    house.calls.clear()
    house.tick(23, 5)
    assert house.calls == ["light.turn_off light.kitchen"]


def test_settings_are_validated():
    settings = modes.settings_from_overrides({"homeModes": {"phones": ["device_tracker.a", "light.x"], "awayAfterMinutes": 0, "actions": {"away": {"lockDoors": False, "bogus": True}}}})
    assert settings.phones == ("device_tracker.a",)
    assert settings.away_after_s == 900
    assert settings.actions["away"] == {"lockDoors": False, "lightsOff": True}

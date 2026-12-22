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
        self.settings = modes.settings_from_overrides({"homeModes": {"phones": [], **raw}})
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


def test_away_waits_for_a_quiet_house(tmp_path):
    house = House(tmp_path, phones=[PHONE], awayAfterMinutes=15)
    motion = row("binary_sensor.living_motion", "on", device_class="motion")
    house.states.append(motion)
    house.tick(12, moment=0)
    house.states[0] = row(PHONE, "not_home")
    assert house.tick(12, 20, moment=1200) == "home"  # phone gone, but someone is moving about
    house.states[-1] = {**row("binary_sensor.living_motion", "off", device_class="motion"), "last_changed": "1970-01-01T00:00:00+00:00"}
    house.tick(12, 21, moment=1260)
    assert house.tick(12, 37, moment=2220) == "away"


def test_dog_alert_when_the_den_gets_cold_while_away(tmp_path):
    sent = []

    async def notify(title, message):
        sent.append(message)

    house = House(tmp_path)
    house.keeper._notify = notify
    den = row("sensor.office_temperature_temperature_2", "58", unit_of_measurement="°F")
    house.states.append(den)
    house.tick(12, moment=0)
    assert sent == [] and house.keeper.state()["pet"]["watching"] is False  # home: not watched
    asyncio.run(house.keeper.set_mode("away", house.states, house.settings, manual=True))
    house.tick(12, 1, moment=60)
    house.tick(12, 12, moment=720)
    assert len(sent) == 1 and "58°F" in sent[0]
    house.tick(12, 30, moment=1800)
    assert len(sent) == 1  # not again for two hours
    house.states[-1] = row("sensor.office_temperature_temperature_2", "68", unit_of_measurement="°F")
    house.tick(12, 31, moment=1860)
    assert house.keeper.state()["pet"]["status"] == "ok"


def test_phones_by_mac_or_name_follow_whichever_tracker_shows_them():
    states = [
        {"entity_id": "device_tracker.iphone_27", "state": "home", "attributes": {"mac": "AA:BB:CC:11:22:33", "host_name": "Sams-iPhone"}},
        {"entity_id": "device_tracker.iphone_3", "state": "not_home", "attributes": {"mac": "aa:bb:cc:dd:ee:ff"}},
    ]
    assert modes.phone_is_home("mac:aa:bb:cc:11:22:33", states)
    assert modes.phone_is_home("name:sam", states)
    assert not modes.phone_is_home("mac:aa:bb:cc:dd:ee:ff", states)
    assert not modes.phone_is_home("name:alex", states)
    settings = modes.settings_from_overrides({"homeModes": {"phones": ["MAC:AA-BB-CC-11-22-33", "name: Sam ", "mac:nope", "light.x"]}})
    assert settings.phones == ("mac:aa:bb:cc:11:22:33", "name:Sam")


def test_the_dog_is_not_watched_on_vacation(tmp_path):
    house = House(tmp_path)
    house.states.append(row("sensor.office_temperature_temperature_2", "50", unit_of_measurement="°F"))
    house.tick(12, moment=0)
    asyncio.run(house.keeper.set_mode("vacation", house.states, house.settings, manual=True))
    house.tick(12, 1, moment=60)
    assert house.keeper.state()["pet"]["watching"] is False


def test_without_chosen_phones_the_house_is_never_away_by_itself(tmp_path):
    settings = modes.settings_from_overrides({})
    assert settings.phones == ()
    keeper = House(tmp_path).keeper
    noon = datetime(2026, 12, 15, 12, 0)
    assert keeper.desired([], noon, 0, settings) == "home"
    assert keeper.desired([], noon, 24 * 3600, settings) == "home"


def test_settings_are_validated():
    settings = modes.settings_from_overrides({"homeModes": {"phones": ["device_tracker.a", "light.x"], "awayAfterMinutes": 0, "actions": {"away": {"lockDoors": False, "bogus": True}}}})
    assert settings.phones == ("device_tracker.a",)
    assert settings.away_after_s == 900
    assert settings.actions["away"] == {"lockDoors": False, "lightsOff": True}

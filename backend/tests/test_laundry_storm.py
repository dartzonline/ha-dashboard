"""Laundry done and storm prep."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app import echo_den, inbox, laundry, laundry_time, storm

UTC = timezone.utc
START = datetime(2026, 12, 22, 15, 0, tzinfo=UTC).timestamp()
MIN = 60.0
WASHER, DRYER = "sensor.washer_current_status", "sensor.dryer_current_status"
OPTIONS = {"washer": ["running", "rinsing", "spinning", "end", "initial", "pause", "power_off"], "dryer": ["running", "cooling", "end", "initial", "pause", "power_off"]}


@pytest.fixture(autouse=True)
def box(tmp_path, monkeypatch):
    fresh = inbox.Inbox(tmp_path / "inbox.json")
    monkeypatch.setattr(inbox, "default", lambda: fresh)
    return fresh


def machine(kind, state, at):
    return {"entity_id": f"sensor.{kind}_current_status", "state": state, "last_changed": datetime.fromtimestamp(at, UTC).isoformat(),
            "attributes": {"friendly_name": f"{kind.capitalize()} Current status", "options": OPTIONS[kind]}}


class House:
    def __init__(self, path):
        self.path, self.sent = path, []
        self.states = {kind: machine(kind, "power_off", START - 9000) for kind in OPTIONS}
        self.restart()

    def restart(self):
        self.watch = laundry.Laundry(self.path, notify=self.notify)

    async def notify(self, title, message):
        self.sent.append(title)

    def at(self, minute, mode="home", **changes):
        now = START + minute * MIN
        for kind, state in changes.items():
            self.states[kind] = machine(kind, state, now)
        asyncio.run(self.watch.tick(list(self.states.values()), mode, now))
        return self

    def wash(self, start=0, **kw):
        return self.at(start).at(start + 1, washer="running").at(start + 20, washer="spinning").at(start + 40, washer="power_off", **kw)

    def status(self, minute):
        return {row["kind"]: row for row in self.watch.status(list(self.states.values()), START + minute * MIN)}


@pytest.fixture
def house(tmp_path):
    return House(tmp_path / "laundry.json")


def test_a_finish_is_seen_even_when_end_was_missed(house, box):
    house.wash()
    assert house.sent == ["Washer is done"]
    assert box.open_items()[0]["title"] == "Washer is done"
    assert house.status(45)["washer"]["detail"] == "Finished 5 min ago"


def test_end_then_off_is_one_finish(house):
    house.at(0).at(1, washer="running").at(20, washer="spinning").at(40, washer="end").at(41, washer="power_off").at(42)
    assert house.sent == ["Washer is done"]


def test_a_stopped_cycle_and_a_dropout_are_not_finishes(house):
    house.at(0).at(1, dryer="running").at(10, dryer="power_off")
    assert house.sent == []
    house.at(20, dryer="cooling").at(21, dryer="unavailable").at(22)
    assert house.sent == []
    house.at(23, dryer="power_off")
    assert house.sent == ["Dryer is done"]


def test_a_forgotten_washer_is_mentioned_once_more(house):
    house.wash().at(120)
    assert house.sent == ["Washer is done"]
    house.at(131).at(132).at(300)
    assert house.sent == ["Washer is done", "Laundry is still in the washer"]
    assert house.status(140)["washer"]["late"] is True


def test_starting_the_dryer_means_it_was_moved(house, box):
    house.wash().at(70, dryer="initial")
    assert house.status(70)["washer"]["status"] == "waiting"  # only switched on
    house.at(71, dryer="running").at(200)
    assert house.sent == ["Washer is done"] and box.open_items() == []


def test_a_dryer_load_is_never_nagged_about(house):
    house.at(0).at(1, dryer="running").at(50, dryer="cooling").at(55, dryer="power_off").at(400)
    assert house.sent == ["Dryer is done"]
    house.at(55 + 15 * 60)
    assert house.status(55 + 15 * 60)["dryer"]["status"] == "idle"


def test_phones_stay_quiet_at_night_and_hear_about_the_washer_in_the_morning(house, box):
    house.wash(mode="night").at(300, mode="night")
    assert house.sent == [] and len(box.open_items()) == 1
    house.at(301)
    assert house.sent == ["Laundry is still in the washer"]


def test_a_restart_mid_cycle_still_sees_the_finish(house):
    house.at(0).at(1, washer="running").at(20, washer="spinning")
    house.restart()
    house.at(40, washer="power_off")
    assert house.sent == ["Washer is done"]
    assert house.watch.emptied(WASHER) is True and house.watch.emptied(WASHER) is False


def test_a_first_look_at_an_idle_machine_says_nothing(house):
    house.at(0, washer="end").at(1, washer="power_off")
    assert house.sent == []


def test_time_left_comes_from_the_machine(house):
    house.at(1, dryer="running")
    states = [*house.states.values(), {"entity_id": "sensor.dryer_remaining_time", "attributes": {"device_class": "timestamp"},
                                       "state": datetime.fromtimestamp(START + 41 * MIN, UTC).isoformat()}]
    [_, dryer] = house.watch.status(states, START + MIN)
    assert (dryer["minutesLeft"], dryer["detail"]) == (40, "Drying · at least 40 min left")
    [shown] = echo_den.laundry_cards({"machines": [dryer]})
    assert shown["title"] == "Dryer is running"


@pytest.mark.parametrize("entity_id,options", [("sensor.dishwasher_status", ["running", "end"]), ("sensor.washer_cycles", None), ("sensor.washer_error", ["ok"])])
def test_only_washers_and_dryers_count(entity_id, options):
    assert laundry.kind_of({"entity_id": entity_id, "state": "47", "attributes": {"options": options} if options else {}}) is None


def load(start_min, said, took):
    """Recorder rows for one automatic load: what the machine said at the start, then how long it ran."""
    start = START + start_min * MIN
    return ([(start - 5, "initial"), (start, "running"), (start + (took - 6) * MIN, "cooling"), (start + took * MIN, "end"), (start + took * MIN + 30, "power_off")],
            [(start - 3, datetime.fromtimestamp(start + said * MIN, UTC).isoformat())])


def test_the_time_left_is_learned_from_loads_on_the_same_setting(house):
    status, ends = [], []
    for index, (said, took) in enumerate([(57, 80), (57, 86), (57, 100), (40, 40), (57, 4)]):
        rows = load(-6000 + index * 300, said, took)
        status, ends = status + rows[0], ends + rows[1]
    house.at(0)
    house.watch.learn(DRYER, status, ends)
    remaining = {"entity_id": "sensor.dryer_remaining_time", "attributes": {"device_class": "timestamp"}}

    def at(minute, state, machine_left):
        now = START + minute * MIN
        if house.states["dryer"]["state"] != state:
            house.states["dryer"] = machine("dryer", state, now)
        states = [*house.states.values(), {**remaining, "state": datetime.fromtimestamp(now + machine_left * MIN, UTC).isoformat()}]
        asyncio.run(house.watch.tick(states, "home", now))
        return house.watch.status(states, now)[1]["detail"]

    at(1, "running", 57)
    at(3, "running", 55)
    assert at(21, "running", 37) == "Drying · about 66 min left"  # usually 86 in all
    assert at(91, "running", 16) == "Drying · about 10 min left"  # only the longest load is a guide now
    assert at(95, "cooling", 6).endswith("about 6 min left")  # by now the machine knows


def test_too_few_loads_or_a_longer_one_than_ever_is_not_guessed():
    past = [{"start": index, "said": 57, "took": 80} for index in range(3)]
    assert laundry_time.left(past[:2], 57, 10, 47, False) == (47, False)
    assert laundry_time.left(past, 57, 90, 16, False) == (16, False)
    assert laundry_time.left(past, 40, 10, 30, False) == (30, False)
    assert len(laundry_time.merge(past, [{"start": 60, "said": 57, "took": 80}, {"start": 9000, "said": 57, "took": 70}])) == 4


# --- storm prep ----------------------------------------------------------------------


def advice(rule, window="tonight", severity="warning"):
    return {"id": f"{rule}:{window}", "window": window, "when": window, "severity": severity, "kind": rule, "title": f"{rule} {window}", "detail": ""}


GARAGE = {"entity_id": "cover.garage", "state": "open", "attributes": {"device_class": "garage", "friendly_name": "Garage"}}
HEAT = {"entity_id": "climate.main", "state": "off", "attributes": {"friendly_name": "Main"}}
WINDOW = {"entity_id": "binary_sensor.volvo_window_front_left", "state": "on", "attributes": {"device_class": "window", "friendly_name": "Volvo window"}}


def rows(weather, states=(), silent=(), bins=None, plan=None, ticked=()):
    return {row["id"]: row for row in storm.checklist(storm.threats(weather), list(states), list(silent), bins or {}, plan, set(ticked))}


def test_only_near_and_serious_weather_counts():
    assert storm.threats([advice("wind", "day2"), advice("rain", severity="info"), advice("heat"), advice("humid")]) == []
    assert rows([]) == {}
    assert [item["kind"] for item in storm.threats([advice("rain"), advice("freeze", severity="info"), advice("wind", severity="critical")])] == ["wind", "rain", "freeze"]


def test_wind_checks_the_garage_and_lists_what_to_tie_down():
    found = rows([advice("wind")], [GARAGE], bins={"enabled": True, "pickupLabel": "Tomorrow"}, ticked=["furniture"])
    assert found["openings"]["label"] == "Close Garage"
    assert found["furniture"]["status"] == "ok" and "bins" in found and "charge" not in found
    assert "taps" not in found and list(found)[-1] == "furniture"
    assert rows([advice("wind", severity="critical")])["charge"]["status"] == "todo"


def test_a_silent_door_is_never_called_closed():
    door = {"entity_id": "binary_sensor.front", "state": "off", "attributes": {"device_class": "door", "friendly_name": "Front"}}
    assert rows([advice("wind")], [door], [{"entityId": "binary_sensor.front", "kind": "door", "name": "Front"}])["openings"]["status"] == "unsure"


def test_a_hard_freeze_adds_the_pipes_and_the_heating():
    mild, hard = rows([advice("freeze", severity="info")], [HEAT]), rows([advice("freeze")], [HEAT])
    assert "pipes" not in mild and "taps" in mild
    assert "pipes" in hard and hard["heating"]["label"] == "Turn the heating on"


def test_rain_asks_about_the_car_windows_and_wind_about_its_charge():
    assert rows([advice("rain")], [WINDOW])["car-windows"]["status"] == "todo"
    assert "openings" not in rows([advice("rain")], [WINDOW])  # the car is not a door of the house
    low = {"departure": {"level": 40, "plugged": False}}
    assert rows([advice("wind", severity="critical")], plan=low)["car"]["label"] == "Plug the car in"
    assert "car" not in rows([advice("rain")], plan=low)


def test_told_once_until_it_gets_worse(tmp_path, box):
    sent = []

    async def notify(title, message):
        sent.append(title)

    log = storm.PrepLog(tmp_path / "s.json", notify)

    def tell(*weather, hour=0, quiet=False):
        found = storm.threats(list(weather))
        asyncio.run(log.tell(found, storm.checklist(found, [], [], {}, None, set()), quiet, START + hour * 3600))

    tell(advice("freeze"), quiet=True)
    assert sent == [] and box.open_items() == []
    tell(advice("wind"))
    assert sent == [] and box.open_items()[0]["title"] == "wind tonight"  # ordinary wind waits in the inbox
    tell(advice("freeze", severity="info"), hour=1)
    tell(advice("freeze"), hour=2)
    tell(advice("freeze"), hour=20)
    tell(advice("freeze", "today", "info"), hour=50)
    assert sent == ["freeze tonight"]
    tell(hour=51)
    assert box.open_items() == []


def test_ticks_are_forgotten_after_the_weather(tmp_path):
    log = storm.PrepLog(tmp_path / "s.json")
    log.tick("salt", True, START)
    log.tick("plants", True, START)
    log.tick("plants", False, START)
    assert log.ticked(START + 3600) == {"salt"}
    assert log.ticked(START + timedelta(days=2).total_seconds()) == set()


def test_den_card_leads_with_the_weather():
    [shown] = echo_den.storm_card({"show": True, "weather": [advice("wind")], "rows": [{"label": "Close Garage", "status": "todo"}]})
    assert (shown["title"], shown["detail"], shown["tone"]) == ("wind tonight", "Close Garage", "warn")
    assert echo_den.storm_card(None) == []

import asyncio
import json
from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from app import holiday_lights as hl

TREE = "switch.tree"
STRING = "light.string_lights_backyard"


def at(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute)


SUNSET_11 = {"kind": "sunset-time", "off": "23:00"}
SUNSET_1AM = {"kind": "sunset-time", "off": "01:00"}


def test_sunset_to_a_time_before_and_after_midnight():
    assert hl.window_open(SUNSET_11, at(12, 15, 18), True) is True
    assert hl.window_open(SUNSET_11, at(12, 15, 23, 0), True) is False
    assert hl.window_open(SUNSET_11, at(12, 16, 2), True) is False  # still dark, but past 11 pm
    assert hl.window_open(SUNSET_1AM, at(12, 15, 23, 30), True) is True
    assert hl.window_open(SUNSET_1AM, at(12, 16, 0, 59), True) is True
    assert hl.window_open(SUNSET_1AM, at(12, 16, 1, 0), True) is False
    assert hl.window_open(SUNSET_1AM, at(12, 15, 16), False) is False  # before sunset
    assert hl.window_open(SUNSET_11, at(12, 15, 18), None) is None


def test_time_to_time_and_always():
    evening = {"kind": "time-time", "on": "17:00", "off": "02:00"}
    assert hl.window_open(evening, at(12, 15, 16, 59), None) is False
    assert hl.window_open(evening, at(12, 15, 17), None) is True
    assert hl.window_open(evening, at(12, 16, 1, 59), None) is True
    assert hl.window_open(evening, at(12, 16, 2), None) is False
    morning = {"kind": "time-time", "on": "06:00", "off": "08:00"}
    assert hl.window_open(morning, at(12, 15, 7), None) is True
    assert hl.window_open(morning, at(12, 15, 9), None) is False
    assert hl.window_open({"kind": "always"}, at(12, 15, 12), None) is True


def test_season_boundaries_wrap_the_new_year():
    season = {"enabled": True, "start": "11-20", "end": "01-06"}
    assert hl.in_season(season, date(2026, 11, 19)) is False
    assert hl.in_season(season, date(2026, 11, 20)) is True
    assert hl.in_season(season, date(2027, 1, 6)) is True
    assert hl.in_season(season, date(2027, 1, 7)) is False
    assert hl.in_season({**season, "enabled": False}, date(2026, 7, 1)) is True
    assert hl.in_season(None, date(2026, 7, 1)) is True
    assert hl.season_key(season, date(2027, 1, 3)) == "2026-11-20"
    assert hl.season_key(season, date(2026, 12, 3)) == "2026-11-20"
    plain = {"enabled": True, "start": "12-01", "end": "12-31"}
    assert hl.season_key(plain, date(2026, 11, 5)) == "2025-12-01"


def test_last_night_of_the_season_runs_until_sunrise():
    group = {"enabled": True, "season": {"enabled": True, "start": "11-20", "end": "01-06"}, "skipNight": None}
    member = {"entityId": TREE, "schedule": {"kind": "sunset-sunrise"}}
    assert hl.member_status(member, group, datetime(2027, 1, 6, 22), True) == "on"
    assert hl.member_status(member, group, datetime(2027, 1, 7, 6), True) == "on"  # Jan 6's night
    assert hl.member_status(member, group, datetime(2027, 1, 7, 18), True) == "out"
    assert hl.member_status(member, group, datetime(2026, 11, 19, 18), True) == "out"
    always = {"entityId": TREE, "schedule": {"kind": "always"}}
    assert hl.member_status(always, group, datetime(2027, 1, 7, 0, 30), None) == "out"


class House:
    def __init__(self, tmp_path, members, season=None):
        self.states = {"sun.sun": {"entity_id": "sun.sun", "state": "above_horizon", "attributes": {}}}
        for member in members:
            self.states[member["entityId"]] = {"entity_id": member["entityId"], "state": "off", "attributes": {}}
        self.calls: list[tuple[str, str, str]] = []
        path = tmp_path / "holiday.json"
        path.write_text(json.dumps({"enabled": True, "members": members, "season": season, "skipNight": None, "runtime": {}}))
        self.keeper = hl.HolidayLights(path, self.call, lambda: {})

    async def call(self, domain, service, data):
        self.calls.append((domain, service, data["entity_id"]))
        entity = self.states[data["entity_id"]]
        if entity["state"] in ("on", "off"):
            entity["state"] = "on" if service == "turn_on" else "off"

    def set(self, entity_id, state):
        self.states[entity_id]["state"] = state

    def tick(self, when, sun=None):
        if sun:
            self.set("sun.sun", sun)
        self.calls.clear()
        asyncio.run(self.keeper.tick(list(self.states.values()), when))
        return [(service, entity_id) for _, service, entity_id in self.calls]


def member(entity_id, schedule, watts=None):
    return {"entityId": entity_id, "name": None, "schedule": schedule, "watts": watts}


def test_sunset_to_eleven_switches_off_once_and_leaves_a_manual_on(tmp_path):
    house = House(tmp_path, [member(STRING, SUNSET_11)])
    assert house.tick(at(12, 15, 16), "above_horizon") == []  # first look in daylight, already off
    assert house.tick(at(12, 15, 17, 30), "below_horizon") == [("turn_on", STRING)]
    assert house.calls[0][0] == "light"
    assert house.tick(at(12, 15, 22, 59)) == []
    assert house.tick(at(12, 15, 23, 0)) == [("turn_off", STRING)]
    house.set(STRING, "on")  # someone wants them on late
    assert house.tick(at(12, 15, 23, 30)) == []
    assert house.tick(at(12, 16, 7, 30), "above_horizon") == []


def test_owed_off_waits_for_an_unreachable_light(tmp_path):
    house = House(tmp_path, [member(TREE, SUNSET_11)])
    house.tick(at(12, 15, 18), "below_horizon")
    house.set(TREE, "unavailable")
    assert house.tick(at(12, 15, 23, 1)) == []
    assert house.tick(at(12, 15, 23, 2)) == []
    house.set(TREE, "on")
    assert house.tick(at(12, 15, 23, 3)) == [("turn_off", TREE)]
    assert house.tick(at(12, 15, 23, 4)) == []


def test_skip_tonight_and_all_off(tmp_path):
    house = House(tmp_path, [member(TREE, {"kind": "sunset-sunrise"})])
    states = lambda: list(house.states.values())  # noqa: E731
    # Pressed at 10 am: means this evening, not last night.
    asyncio.run(house.keeper.skip(True, at(12, 15, 10), states()))
    assert house.keeper.group()["skipNight"] == "2026-12-15"
    assert house.tick(at(12, 15, 18), "below_horizon") == []
    assert house.tick(at(12, 16, 13), "above_horizon") == []
    assert house.tick(at(12, 16, 18), "below_horizon") == [("turn_on", TREE)]
    # All off during the evening keeps them off for the rest of the night.
    house.calls.clear()
    failed = asyncio.run(house.keeper.all_switch(False, at(12, 16, 19), states()))
    assert failed == [] and house.states[TREE]["state"] == "off"
    assert house.tick(at(12, 16, 19, 1)) == []
    assert house.keeper.group()["skipNight"] == "2026-12-16"
    asyncio.run(house.keeper.all_switch(True, at(12, 16, 20), states()))
    assert house.keeper.group()["skipNight"] is None


def test_out_of_season_restart_touches_nothing(tmp_path):
    house = House(tmp_path, [member(TREE, {"kind": "sunset-sunrise"})], season={"enabled": True, "start": "11-20", "end": "01-06"})
    house.set(TREE, "on")
    assert house.tick(datetime(2026, 7, 4, 21), "below_horizon") == []
    assert house.tick(datetime(2026, 7, 5, 9), "above_horizon") == []


def test_runtime_and_cost(tmp_path):
    house = House(tmp_path, [member(TREE, {"kind": "always"}, watts=100), member(STRING, {"kind": "always"})])
    house.states["sensor.string_lights_backyard_power"] = {"entity_id": "sensor.string_lights_backyard_power", "state": "30", "attributes": {"unit_of_measurement": "W"}}
    house.tick(at(12, 15, 18))  # switches both on
    for minute in range(1, 61):
        house.tick(at(12, 15, 18, 0).replace(hour=18 + minute // 60, minute=minute % 60))
    report = house.keeper.report(list(house.states.values()), at(12, 15, 19, 1), 0.15)
    tree = next(row for row in report["members"] if row["entityId"] == TREE)
    string = next(row for row in report["members"] if row["entityId"] == STRING)
    assert tree["hoursTonight"] == pytest.approx(1.0, abs=0.02)
    assert tree["costTonight"] == pytest.approx(0.015, abs=0.006)  # 0.1 kWh * $0.15
    assert string["wattsSource"] == "sensor"
    assert string["powerSensor"] == "sensor.string_lights_backyard_power"
    # The next noon starts a new night; the season keeps counting.
    house.tick(at(12, 16, 12, 1))
    report = house.keeper.report(list(house.states.values()), at(12, 16, 12, 2), 0.15)
    tree = next(row for row in report["members"] if row["entityId"] == TREE)
    assert tree["hoursTonight"] < 0.1
    assert tree["hoursSeason"] >= 1.0


def test_energy_cost_math():
    assert hl.energy_cost(1000, 0.15) == 0.15
    assert hl.energy_cost(50 * 6, 0.12) == 0.04  # 50 W for six hours
    assert hl.energy_cost(0, 0.2) == 0


def test_tonight_window_from_the_sun():
    zone = timezone.utc
    sun_up = {"state": "above_horizon", "attributes": {"next_setting": "2026-12-15T23:31:00+00:00", "next_rising": "2026-12-16T13:21:00+00:00"}}
    now = datetime(2026, 12, 15, 20, tzinfo=zone)
    start, end = hl.tonight_window({"kind": "sunset-sunrise"}, now, sun_up)
    assert (start.hour, start.minute, end.day, end.hour) == (23, 31, 16, 13)
    start, end = hl.tonight_window({"kind": "sunset-time", "off": "05:00"}, now, sun_up)
    assert (end.day, end.hour) == (16, 5)
    sun_down = {"state": "below_horizon", "attributes": {"next_setting": "2026-12-16T23:31:00+00:00", "next_rising": "2026-12-16T13:21:00+00:00"}}
    late = datetime(2026, 12, 16, 6, tzinfo=zone)  # past a 5 am off: shows the next night
    start, end = hl.tonight_window({"kind": "sunset-time", "off": "05:00"}, late, sun_down)
    assert (start.day, end.day, end.hour) == (16, 17, 5)
    assert hl.tonight_window({"kind": "always"}, now, sun_up) == (None, None)


def test_discovery_offer():
    group = {"members": [{"entityId": TREE}]}
    assert hl.can_offer({"entityId": "switch.porch_wreath", "festive": True}, group) is True
    assert hl.can_offer({"entityId": "switch.porch_wreath", "festive": False}, group) is False
    assert hl.can_offer({"entityId": TREE, "festive": True}, group) is False
    assert hl.can_offer({"entityId": "lock.front", "festive": True}, group) is False
    assert hl.can_offer({"entityId": "light.x", "label": "Christmas garland"}, group) is True


def test_payload_validation():
    with pytest.raises(ValidationError):
        hl.Schedule(kind="sunset-time")
    with pytest.raises(ValidationError):
        hl.Schedule(kind="time-time", on="18:00", off="18:00")
    with pytest.raises(ValidationError):
        hl.GroupPayload(members=[hl.Member(entityId=TREE), hl.Member(entityId=TREE)])
    with pytest.raises(ValidationError):
        hl.Member(entityId="lock.front")


def test_router_round_trip(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    house = House(tmp_path, [member(TREE, {"kind": "sunset-sunrise"})])
    house.states["switch.porch_wreath"] = {"entity_id": "switch.porch_wreath", "state": "off", "attributes": {"friendly_name": "Porch wreath"}}

    async def get_states():
        return list(house.states.values())

    async def get_now():
        return at(12, 15, 18)

    app = FastAPI()
    app.include_router(hl.build_router(house.keeper, get_states, get_now, lambda: 0.15))
    client = TestClient(app)
    body = client.get("/api/holiday-lights").json()
    assert body["members"][0]["entityId"] == TREE and body["ratePerKwh"] == 0.15
    assert client.get("/api/holiday-lights/suggestions").json()["suggestions"] == [{"entityId": "switch.porch_wreath", "label": "Porch wreath"}]
    assert client.get("/api/holiday-lights/offer", params={"entityId": "switch.porch_wreath", "festive": "true"}).json() == {"offer": True}
    added = client.post("/api/holiday-lights/members", json={"entityId": "switch.porch_wreath", "schedule": {"kind": "sunset-time", "off": "23:00"}}).json()
    assert added["added"] is True and len(added["members"]) == 2
    assert client.post("/api/holiday-lights/members", json={"entityId": "switch.porch_wreath"}).json()["added"] is False
    saved = client.put("/api/holiday-lights", json={"enabled": True, "members": [{"entityId": TREE, "watts": 20}], "season": {"start": "11-20", "end": "01-06"}}).json()
    assert [row["entityId"] for row in saved["members"]] == [TREE] and saved["members"][0]["wattsSource"] == "set"
    assert client.put("/api/holiday-lights", json={"members": [{"entityId": TREE, "schedule": {"kind": "sunset-time"}}]}).status_code == 422
    assert client.post("/api/holiday-lights/skip", json={"skip": True}).json()["skipTonight"] is True
    assert client.delete(f"/api/holiday-lights/members/{TREE}").json()["members"] == []

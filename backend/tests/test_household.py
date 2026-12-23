"""Silent devices, the bedtime and leaving cards, suggested rules, comfort and wear."""

import asyncio
from datetime import date, datetime, time as clock_time, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import bedtime, comfort, household, inbox, laundry, leaving, panel_lock, rules, silence, slow_cache, storm, suggestions, wear

UTC = timezone.utc
NOW = datetime(2026, 12, 22, 22, 0, tzinfo=UTC)  # a Tuesday
T = NOW.timestamp()
HOUR = 3600.0


def row(entity_id, state, age_h=0.1, reported_h=None, **attributes):
    stamp = datetime.fromtimestamp(T - age_h * HOUR, UTC).isoformat()
    entity = {"entity_id": entity_id, "state": state, "last_changed": stamp, "last_updated": stamp, "attributes": attributes}
    if reported_h is not None:
        entity["last_reported"] = datetime.fromtimestamp(T - reported_h * HOUR, UTC).isoformat()
    return entity


def door(entity_id, state="off", age_h=2.0, **attributes):
    return row(entity_id, state, age_h, device_class="door", **attributes)


LOCK = row("lock.patio_door", "locked", 100, friendly_name="Patio Door")
PATIO = door("binary_sensor.patio_door", friendly_name="Patio Door")


# --- silent devices ------------------------------------------------------------------


def test_a_lock_whose_door_moved_since_is_not_believed():
    [item] = silence.find([LOCK, PATIO], {}, T)
    assert (item["entityId"], item["kind"], item["reason"]) == ("lock.patio_door", "lock", "contradiction")
    assert "opened 2 h ago" in item["detail"]


def test_a_quiet_lock_is_believed_without_evidence():
    assert silence.find([LOCK], {}, T) == []
    assert silence.find([LOCK, door("binary_sensor.patio_door", age_h=101)], {}, T) == []
    # Still reporting, just never changing.
    assert silence.find([row("lock.patio_door", "locked", 100, reported_h=0.1), PATIO], {}, T) == []
    # Which of two doors it belongs to is a guess, so none is made.
    assert silence.find([LOCK, PATIO, door("binary_sensor.patio_side_door")], {}, T) == []


def test_a_door_closed_just_after_locking_is_not_a_contradiction():
    assert silence.find([row("lock.patio_door", "locked", 2.1), PATIO], {}, T) == []


def test_a_silent_hub_takes_its_devices_with_it():
    states = [row("lock.shed", "locked", 9), row("binary_sensor.hall", "on", 9, device_class="motion"),
              row("sensor.a", "70", 9, device_class="temperature"), row("sensor.b", "40", 8, device_class="humidity")]
    hub = {str(entity["entity_id"]): "hub" for entity in states}
    assert [item["kind"] for item in silence.find(states, hub, T)] == ["lock", "motion"]
    states[2] = row("sensor.a", "70", 9, reported_h=1, device_class="temperature")
    assert silence.find(states, hub, T) == []
    # Quiet devices with nothing that normally chatters prove nothing.
    assert silence.find([row("lock.shed", "locked", 90)], {"lock.shed": "hub"}, T) == []


def test_unavailable_devices_but_not_the_car_or_leftovers():
    states = [row("lock.shed", "unavailable"), row("lock.volvo_lock", "unavailable"),
              door("binary_sensor.pantry_door", "unavailable"), door("binary_sensor.kitchen_pantry_door")]
    assert [item["entityId"] for item in silence.find(states, {}, T)] == ["lock.shed"]


def test_a_restart_does_not_bring_a_silent_lock_back(tmp_path, monkeypatch):
    monkeypatch.setattr(inbox, "_default", inbox.Inbox(tmp_path / "inbox.json"))
    watch = silence.SilenceWatch()
    asyncio.run(watch.tick([LOCK, PATIO], {}, "home", T))
    assert inbox.default().open_items() == []  # not on the first look
    asyncio.run(watch.tick([LOCK, PATIO], {}, "home", T + 700))
    assert inbox.default().open_items()[0]["key"] == "silent"
    crowd = [row(f"sensor.x{index}", "1", 0) for index in range(12)]
    [item] = watch.look([row("lock.patio_door", "locked", 0), row("binary_sensor.patio_door", "off", 0, device_class="door"), *crowd], {}, T)
    assert item["lastHeard"] == silence.find([LOCK, PATIO], {}, T)[0]["lastHeard"]
    asyncio.run(watch.tick([row("lock.patio_door", "locked", 0), PATIO], {}, "home", T + 800))
    assert inbox.default().open_items() == []


def test_night_says_when_a_lock_cannot_be_confirmed_once(tmp_path, monkeypatch):
    monkeypatch.setattr(inbox, "_default", inbox.Inbox(tmp_path / "inbox.json"))
    sent = []

    async def notify(title, message):
        sent.append(title)

    watch = silence.SilenceWatch(notify)
    for mode in ("night", "home", "night", "night"):  # the first look only learns the mode
        asyncio.run(watch.tick([LOCK, PATIO], {}, mode, T))
    assert sent == ["Can't confirm: Patio Door"]


# --- bedtime -------------------------------------------------------------------------


@pytest.mark.parametrize("hour,shown", [(19, False), (20, True), (23, True), (1, True), (4, False), (12, False)])
def test_bedtime_shows_in_the_evening(hour, shown):
    assert bedtime.showing(datetime(2026, 12, 22, hour), clock_time(22, 30)) is shown


def test_bedtime_check_never_calls_a_silent_lock_fine():
    states = [LOCK, PATIO, row("lock.front", "unlocked", friendly_name="Front"), door("binary_sensor.media_door", "on"),
              row("cover.garage", "open", device_class="garage", friendly_name="Garage"), row("light.kitchen", "on", friendly_name="Kitchen")]
    silent = silence.find(states, {}, T)
    rows = {item["id"]: item for item in bedtime.check(states, silent, {"enabled": True, "pickupLabel": "Tomorrow", "kinds": ["trash"], "done": False})}
    assert rows["locks"]["status"] == "todo" and rows["locks"]["label"] == "1 door unlocked"
    assert rows["locks-unsure"]["label"] == "Check Patio Door"
    assert rows["garage"]["status"] == "todo" and rows["bins"]["status"] == "todo"
    assert rows["doors"]["status"] == "ok"  # the media room door is an inside door
    assert rows["lights"]["detail"] == "Kitchen"
    assert bedtime.targets(states, silent) == {
        ("lock", "lock"): ["lock.patio_door", "lock.front"], ("cover", "close_cover"): ["cover.garage"], ("light", "turn_off"): ["light.kitchen"]}


def test_bedtime_only_ever_locks_and_closes():
    states = [row("lock.a", state) for state in ("locked", "unlocked", "jammed", "unavailable")] + [row("cover.garage", "closed", device_class="garage")]
    assert set(bedtime.targets(states, [])) == {("lock", "lock")}


# --- leaving -------------------------------------------------------------------------


def test_leaving_shows_before_the_usual_time_on_weekdays():
    at = lambda day, hour, minute=0: datetime(2026, 12, day, hour, minute, tzinfo=UTC)  # noqa: E731
    assert leaving.showing(at(22, 7), 8 * 60 + 15) and leaving.showing(at(22, 8, 30), 8 * 60 + 15)
    assert not leaving.showing(at(22, 6), 8 * 60 + 15) and not leaving.showing(at(22, 9), 8 * 60 + 15)
    assert not leaving.showing(at(26, 7), 8 * 60 + 15)
    assert leaving.showing(at(22, 7), None)


def test_leaving_rows_put_what_needs_doing_first():
    forecast = {"hourly": {"time": ["2026-12-22T07:00", "2026-12-22T12:00", "2026-12-22T23:00"], "apparent_temperature": [2, 10, 30], "precipitation_probability": [0, 60, 90]}}
    weather = leaving.weather_row(forecast, datetime(2026, 12, 22, 7, 20), True)
    assert weather == {"id": "weather", "status": "todo", "label": "Take an umbrella", "detail": "Feels 36° now, 50° later · 60% rain"}
    car = leaving.car_row({"departure": {"level": 90, "plugged": True, "needsPlug": False}})
    result = leaving.rows(weather, car, {"enabled": True, "pickupLabel": "Today", "kinds": ["trash"], "done": False}, [], [])
    assert [(item["id"], item["status"]) for item in result] == [("weather", "todo"), ("bins", "todo"), ("car", "ok"), ("left", "ok")]
    assert leaving.weather_row(None, datetime(2026, 12, 22), True) is None and leaving.car_row({"available": False}) is None


# --- suggestions ---------------------------------------------------------------------


def day_at(back, hour, minute=0):
    return (NOW.replace(hour=hour, minute=minute) - timedelta(days=back)).timestamp()


def light_history(minutes_by_day):
    points = [(day_at(8, 0), "off")]
    for back, runs in minutes_by_day.items():
        for index, length in enumerate(runs):
            start = day_at(back, 6 + index * 4, back * 7 % 50)
            points += [(start, "on"), (start + length * 60, "off")]
    return points


PANTRY = row("light.pantry", "off", friendly_name="Pantry light")
FORGOTTEN = {"light.pantry": light_history({1: [4, 90], 2: [3, 80], 3: [5, 70], 4: [4], 5: [3]})}


def test_a_light_left_on_becomes_a_suggestion_until_answered():
    [item] = suggestions.find(FORGOTTEN, [PANTRY], [], set(), UTC, T)
    assert item["title"] == "Turn off Pantry light after 10 minutes" and "3 days" in item["because"]
    assert item["rule"]["trigger"]["forMinutes"] == 10
    assert suggestions.find(FORGOTTEN, [PANTRY], [], {item["id"]}, UTC, T) == []
    assert suggestions.find(FORGOTTEN, [PANTRY], [rules.validate_rule(item["rule"])], set(), UTC, T) == []


def test_the_same_time_every_day_becomes_a_suggestion():
    points = [(day_at(8, 0), "off")]
    for back in range(1, 7):
        points += [(day_at(back, 18, back), "on"), (day_at(back, 19 + back % 4, 10 * (back % 5)), "off")]
    found = suggestions.find({"light.porch_lamp": points}, [row("light.porch_lamp", "off", friendly_name="Lamp")], [], set(), UTC, T)
    assert [item["title"] for item in found] == ["Turn on Lamp at 6:03 pm for 156 minutes"]
    assert [action["type"] for action in found[0]["rule"]["actions"]] == ["service", "wait", "service"]
    busy = points + [(day_at(back, hour, 30 * half), "on" if half else "off") for back in range(1, 7) for hour in range(8, 16) for half in (0, 1)]
    assert suggestions.find({"light.porch_lamp": busy}, [row("light.porch_lamp", "off", friendly_name="Lamp")], [], set(), UTC, T) == []


def test_the_garage_only_ever_gets_an_alert():
    points = [(day_at(8, 0), "closed")]
    for back in (1, 2, 3):
        points += [(day_at(back, 20), "open"), (day_at(back, 21), "closed")]
    [item] = suggestions.find({"cover.garage": points}, [row("cover.garage", "closed", device_class="garage")], [], set(), UTC, T)
    assert [action["type"] for action in item["rule"]["actions"]] == ["notify"]


# --- comfort -------------------------------------------------------------------------


def stats(values, today=NOW.date()):
    return [{"start": datetime.combine(today - timedelta(days=len(values) - index), datetime.min.time(), UTC).timestamp() * 1000, "mean": value}
            for index, value in enumerate(values)]


def test_a_change_is_judged_by_the_days_around_it(tmp_path):
    log = comfort.ChangeLog(tmp_path / "comfort.json")
    log.add("sensor.media", "vent_open", NOW.date() - timedelta(days=4))
    balance = {"reference": {"entityId": "sensor.main"}, "rooms": [{"entityId": "sensor.media", "label": "Media"}]}
    report = comfort.report(balance, {"sensor.media": stats([62 + index % 2 for index in range(6)] + [64] + [67, 68, 67]), "sensor.main": stats([70 + index % 2 for index in range(6)] + [70, 70, 71, 70])}, log.load(), UTC, NOW.date())
    [change] = report["rooms"][0]["changes"]
    assert (change["verdict"], change["before"], change["after"], change["label"]) == ("better", 8.0, 3.0, "Opened the vent")
    assert len(report["rooms"][0]["daily"]) == comfort.DAYS and report["rooms"][0]["daily"][0]["gap"] is None
    assert comfort.judge(report["rooms"][0]["daily"], NOW.date())["verdict"] == "waiting"
    assert log.remove(change["id"]) and not log.remove(change["id"])


def test_a_frozen_thermostat_is_not_compared_with():
    balance = {"reference": {"entityId": "sensor.main"}, "rooms": [{"entityId": "sensor.media", "label": "Media", "offset": 9.9, "status": "warm"}]}
    series = {"sensor.media": stats([60 + index % 3 for index in range(10)]), "sensor.main": stats([70 + index % 3 for index in range(6)] + [68.5] * 4)}
    report = comfort.report(balance, series, [], UTC, NOW.date())
    [room] = report["rooms"]
    assert report["referenceFrozenSince"] == (NOW.date() - timedelta(days=4)).isoformat()
    assert (room["offset"], room["status"], room["daily"][-1]["gap"]) == (-10.0, "cool", None)
    series = {"sensor.media": stats([60] * 10), "sensor.main": stats([70 + index % 3 for index in range(10)])}
    assert comfort.report(balance, series, [], UTC, NOW.date())["rooms"][0]["status"] == "stale"


# --- wear ----------------------------------------------------------------------------


def means(values):
    return {date(2026, 11, 1) + timedelta(days=index): value for index, value in enumerate(values)}


def test_battery_days_left_from_the_slope_since_it_was_changed():
    assert wear.days_left(means([40 - index for index in range(20)]))[0] == 16
    assert wear.days_left(means([20, 15, 10] + [100 - index for index in range(20)]))[0] == 76
    assert wear.days_left(means([80] * 30))[0] is None
    assert wear.days_left(means([40, 30, 20]))[0] is None


def test_wear_lists_what_to_do_first_and_writes_one_note():
    battery = lambda name, level: row(f"sensor.{name}_battery", str(level), device_class="battery", friendly_name=f"{name.title()} Battery")  # noqa: E731
    dropouts = [{"entityId": "media_player.projector", "name": "Projector", "kind": "device", "dropouts": 8, "perDay": 1.1, "usualHour": 3}]
    found = wear.items([battery("guest", 10), battery("hall", 90), battery("my_iphone", 5)], {}, dropouts, {"status": "ok"}, None, UTC, NOW.date())
    assert [(item["name"], item["status"]) for item in found] == [("Guest", "act"), ("Projector", "watch")]
    title, text = wear.note(found)
    assert title == "1 thing to fix this week" and "Projector: Dropped off 8 times in a week, mostly around 3 am" in text
    assert wear.note([]) is None


def test_the_note_goes_out_once_on_sunday(tmp_path):
    log, sunday = wear.NoteLog(tmp_path / "note.json"), datetime(2026, 12, 20, 9, 30)
    assert log.due(sunday) and not log.due(sunday.replace(hour=8)) and not log.due(NOW)
    log.sent(sunday.date())
    assert not log.due(sunday)


# --- the API ---------------------------------------------------------------------------


@pytest.fixture
def house(tmp_path, monkeypatch):
    slow_cache.clear()
    calls = []

    def later(value):
        async def give(*_):
            return value
        return give

    async def run(asked):
        calls.append(asked)
        return []

    engine = rules.RuleEngine(tmp_path / "rules.json", later(None), later(None), later(None), lambda: "home", lambda: ())
    sources = household.Sources(
        get_states=later([LOCK, PATIO, PANTRY]), get_origins=later({}), get_history=later(FORGOTTEN), get_statistics=later({}), get_zone=later(UTC),
        get_imperial=later(True), get_bins=later({"enabled": False}), get_night_start=lambda: clock_time(22, 30), get_departure=later(None),
        get_forecast=later(None), get_rooms=later({"rooms": [{"entityId": "sensor.media", "label": "Media"}]}), get_dropouts=later(None),
        get_fridge=later(None), get_garage=later(None), run_calls=run)
    checks = household.Household(sources, silence.SilenceWatch(), engine, suggestions.Dismissed(tmp_path / "no.json"), comfort.ChangeLog(tmp_path / "c.json"),
                                 laundry.Laundry(tmp_path / "l.json"), storm.PrepLog(tmp_path / "s.json"))
    monkeypatch.setattr(household, "SETTLE_S", 0)
    monkeypatch.setattr(household.time, "time", lambda: T)
    app = FastAPI()
    app.include_router(household.build_router(checks, []))
    app.add_exception_handler(panel_lock.PinRequired, panel_lock.pin_required_handler)
    client = TestClient(app)
    client.calls, client.engine = calls, engine
    return client


def test_bedtime_needs_a_yes_and_locks_silent_locks_too(house):
    assert house.post("/api/actions/bedtime", json={}).status_code == 400 and house.calls == []
    body = house.post("/api/actions/bedtime", json={"confirm": True}).json()
    assert house.calls == [{("lock", "lock"): ["lock.patio_door"]}]
    assert body["sent"] == 1 and any(item["status"] == "unsure" for item in body["rows"])  # still not confirmed


def test_accepting_a_suggestion_adds_the_servers_rule_and_no_means_no(house):
    [item] = house.get("/api/rule-suggestions").json()["suggestions"]
    assert house.post("/api/rule-suggestions/nonsense/accept").status_code == 404
    assert house.post(f"/api/rule-suggestions/{item['id']}/accept").json()["suggestions"] == []
    assert [rule["name"] for rule in house.engine.rules] == ["Pantry light off after 10 min"] and house.engine.rules[0]["enabled"]
    house.engine.delete(house.engine.rules[0]["id"])
    assert house.post(f"/api/rule-suggestions/{item['id']}/dismiss").json()["suggestions"] == []


def test_the_pages_read(house):
    assert house.get("/api/silent").json()["items"][0]["entityId"] == "lock.patio_door"
    assert house.get("/api/leaving").json()["rows"] and house.get("/api/wear").json() == {"items": []}
    assert house.post("/api/comfort/changes", json={"entityId": "sensor.other", "action": "vent_open"}).status_code == 422
    room = house.post("/api/comfort/changes", json={"entityId": "sensor.media", "action": "vent_open"}).json()["rooms"][0]
    assert house.delete(f"/api/comfort/changes/{room['changes'][0]['id']}").json()["rooms"][0]["changes"] == []


def test_the_den_display_gets_the_leaving_card_only_in_time():
    from app import echo_den
    rows = [{"id": "bins", "status": "todo", "label": "Bins to the curb", "detail": ""}, {"id": "weather", "status": "ok", "label": "Coat weather", "detail": "Feels 36° now"}]
    assert echo_den.leaving_card(None) == [] and echo_den.leaving_card({"show": False, "rows": rows}) == []
    [shown] = echo_den.leaving_card({"show": True, "rows": rows})
    assert (shown["title"], shown["detail"]) == ("Bins to the curb", "Feels 36° now")
    assert echo_den.alerts([], [], [{"kind": "lock", "name": "Patio Door"}]) == ["Patio Door lock not reporting"]


def test_storm_and_laundry_answer_and_take_ticks(house):
    assert house.get("/api/storm").json() == {"show": False, "weather": [], "rows": []}
    assert house.post("/api/storm/furniture", json={"done": True}).status_code == 200
    assert house.post("/api/storm/openings", json={"done": True}).status_code == 422
    assert house.get("/api/laundry").json() == {"machines": []}
    assert house.post("/api/laundry/sensor.washer/emptied").status_code == 404

from datetime import date, datetime, timedelta, timezone

from app import habits

UTC = timezone.utc
TODAY = date(2026, 12, 16)


def at(day_offset, hour, minute=0):
    return datetime.combine(TODAY - timedelta(days=day_offset), datetime.min.time(), UTC).timestamp() + hour * 3600 + minute * 60


def door(opens_by_day):
    points = [(at(7, 0), "off")]
    for offset, count in opens_by_day.items():
        for index in range(count):
            points += [(at(offset, 8, index * 2), "on"), (at(offset, 8, index * 2 + 1), "off")]
    return points


def test_fridge_openings_per_day_and_usual():
    report = habits.openings(door({6: 30, 5: 34, 4: 36, 3: 38, 2: 35, 1: 36, 0: 60}), UTC, TODAY)
    assert [row["count"] for row in report["perDay"]] == [30, 34, 36, 38, 35, 36, 60]
    assert report["today"] == 60 and report["usual"] == 35.5 and report["busier"] is True
    quiet = habits.openings(door({1: 36, 2: 36, 3: 36, 0: 30}), UTC, TODAY)
    assert quiet["busier"] is False


def test_pantry_light_minutes_today_and_long_sessions():
    points = [
        (at(3, 20), "on"), (at(3, 21), "off"),  # 60 min: left on
        (at(1, 9), "on"), (at(1, 9, 5), "off"),  # 5 min: fine
        (at(0, 7), "on"), (at(0, 7, 20), "off"),  # 20 min today: left on
        (at(0, 12), "on"),  # on now
    ]
    now = at(0, 12, 30)
    report = habits.light_sessions(points, UTC, now, TODAY)
    assert report["onNow"] is True and report["onForMin"] == 30
    assert report["minutesToday"] == 50 and report["longestTodayMin"] == 30
    assert report["longSessions"] == 3


def test_light_on_since_yesterday_counts_only_today():
    report = habits.light_sessions([(at(1, 23), "on"), (at(0, 1), "off")], UTC, at(0, 12), TODAY)
    assert report["minutesToday"] == 60 and report["onNow"] is False


def test_thermostat_flip_flop():
    points = [(at(6, 0), "heat")]
    for hour in (8, 11, 14, 17):  # four switches today
        points.append((at(0, hour), "cool" if hour in (8, 14) else "heat"))
    points.append((at(2, 12), "off"))  # off is neither side
    report = habits.flips(points, UTC, TODAY)
    assert report["today"] == 4 and report["week"] == 4
    assert report["status"] == "flip-flop" and "set points" in report["advice"]
    assert habits.flips([(at(3, 0), "heat")], UTC, TODAY)["status"] == "steady"


def test_batteries_low_first_with_replaced_day(tmp_path):
    log = habits.BatteryLog(tmp_path / "battery-log.json")
    states = [
        {"entity_id": "sensor.guest_bedroom_sensor_battery", "state": "10", "attributes": {"device_class": "battery", "friendly_name": "Guest bedroom sensor Battery"}},
        {"entity_id": "sensor.front_door_battery", "state": "28", "attributes": {"device_class": "battery", "friendly_name": "Front door battery"}},
        {"entity_id": "sensor.phone_battery", "state": "80", "attributes": {"device_class": "battery"}},
        {"entity_id": "sensor.gone_battery", "state": "unavailable", "attributes": {"device_class": "battery"}},
    ]
    log.mark("sensor.front_door_battery", TODAY)
    rows = habits.batteries(states, log.load())
    assert [row["name"] for row in rows] == ["Guest bedroom sensor", "Front door"]
    assert rows[0]["severity"] == "critical" and rows[1]["severity"] == "low"
    assert rows[1]["replacedOn"] == "2026-12-16" and rows[0]["replacedOn"] is None

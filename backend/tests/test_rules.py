import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import arrivals, rules

UTC = timezone.utc
START = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
PANTRY_DOOR = "binary_sensor.kitchen_pantry_door_door"
PANTRY_LIGHT = "light.smart_wi_fi_switch_2"
GARAGE = "cover.ratgdov25i_8e54c8_door"
FRONT = "lock.living_room_front_door"
PHONE = "device_tracker.anils_iphone_2"


def row(entity_id, state, last_changed=None, **attributes):
    entity = {"entity_id": entity_id, "state": state, "attributes": attributes}
    if last_changed is not None:
        entity["last_changed"] = last_changed.isoformat()
    return entity


class House:
    """Fake states and a fake call_service; one `tick(minutes)` is one look at the house."""

    def __init__(self, tmp_path, phones=(PHONE,)):
        self.states = {
            PANTRY_DOOR: row(PANTRY_DOOR, "on", device_class="door", friendly_name="Pantry door"),
            PANTRY_LIGHT: row(PANTRY_LIGHT, "on", friendly_name="Pantry light"),
            GARAGE: row(GARAGE, "closed", device_class="garage", friendly_name="Garage door"),
            FRONT: row(FRONT, "unlocked", friendly_name="Front door"),
            PHONE: row(PHONE, "home", friendly_name="Anil's iPhone"),
            "sun.sun": row("sun.sun", "above_horizon", next_setting=(START + timedelta(hours=5)).isoformat(), next_rising=(START + timedelta(hours=19)).isoformat()),
        }
        self.calls = []
        self.alerts = []
        self.posted = []
        self.mode = "home"
        self.phones = tuple(phones)
        self.engine = rules.RuleEngine(
            tmp_path / "rules.json", self.call, self.notify, self.set_mode, lambda: self.mode, lambda: self.phones,
            presence_path=tmp_path / "presence.json", post_message=lambda *posted: self.posted.append(posted),
        )
        self.now = START

    async def call(self, domain, service, data):
        self.calls.append(f"{domain}.{service} {data['entity_id']}")

    async def notify(self, title, message):
        self.alerts.append((title, message))

    async def set_mode(self, mode, states):
        self.mode = mode

    def set(self, entity_id, state):
        self.states[entity_id] = {**self.states[entity_id], "state": state}

    def add(self, **raw):
        return self.engine.add(rules.validate_rule({"name": "Test", "enabled": True, **raw}))

    def tick(self, minutes=1.0):
        self.now += timedelta(minutes=minutes)
        return asyncio.run(self.engine.tick(list(self.states.values()), self.now, self.now.timestamp()))


def pantry_rule(house, minutes=2):
    return house.add(
        trigger={"type": "state", "entityId": PANTRY_DOOR, "to": "off", "forMinutes": minutes},
        actions=[{"type": "service", "entityId": PANTRY_LIGHT, "service": "turn_off"}],
    )


def test_state_trigger_for_minutes_fires_once_after_the_wait(tmp_path):
    house = House(tmp_path)
    pantry_rule(house)
    house.tick()
    house.set(PANTRY_DOOR, "off")
    assert house.tick() == []
    assert house.tick() == []
    assert house.tick() != []
    assert house.calls == [f"light.turn_off {PANTRY_LIGHT}"]
    for _ in range(5):
        house.tick()
    assert len(house.calls) == 1  # held state does not fire again


def test_for_minutes_resets_when_the_state_breaks(tmp_path):
    house = House(tmp_path)
    pantry_rule(house)
    house.tick()
    house.set(PANTRY_DOOR, "off")
    house.tick()
    house.set(PANTRY_DOOR, "on")
    house.tick()
    house.set(PANTRY_DOOR, "off")
    house.tick()
    house.tick()
    assert house.calls == []
    house.tick()
    assert len(house.calls) == 1


def test_edge_not_level_already_in_state_at_start(tmp_path):
    house = House(tmp_path)
    house.set(PANTRY_DOOR, "off")
    pantry_rule(house, minutes=0)
    for _ in range(4):
        house.tick()
    assert house.calls == []


def test_rule_saved_while_already_in_state_waits_for_a_change(tmp_path):
    house = House(tmp_path)
    house.set(PANTRY_DOOR, "off")
    house.tick()
    pantry_rule(house, minutes=0)
    house.tick()
    assert house.calls == []
    house.set(PANTRY_DOOR, "on")
    house.tick()
    house.set(PANTRY_DOOR, "off")
    house.tick()
    assert house.calls == [f"light.turn_off {PANTRY_LIGHT}"]


def test_flip_between_looks_still_counts(tmp_path):
    house = House(tmp_path)
    house.set(PANTRY_DOOR, "off")
    pantry_rule(house, minutes=0)
    house.tick()
    # Opened and closed again within the minute: same state, newer last_changed.
    house.states[PANTRY_DOOR]["last_changed"] = (house.now + timedelta(seconds=30)).isoformat()
    house.tick()
    assert house.calls == [f"light.turn_off {PANTRY_LIGHT}"]


def test_time_trigger_with_weekdays(tmp_path):
    house = House(tmp_path)
    house.add(trigger={"type": "time", "at": "12:05", "weekdays": [1]}, actions=[{"type": "panel", "message": "Lunch"}])
    fired = [bool(house.tick()) for _ in range(8)]
    assert fired == [False, False, False, False, True, False, False, False]  # 2026-12-15 is a Tuesday
    assert house.engine.recent_messages(house.now.timestamp())[0]["message"] == "Lunch"
    assert house.posted[0][:2] == ("Test", "Lunch")
    other = House(tmp_path / "x")
    (tmp_path / "x").mkdir(exist_ok=True)
    other.add(trigger={"type": "time", "at": "12:05", "weekdays": [0]}, actions=[{"type": "panel", "message": "x"}])
    assert not any(other.tick() for _ in range(8))


def test_sun_trigger_with_offset_before_and_after(tmp_path):
    house = House(tmp_path)
    before = house.add(trigger={"type": "sun", "event": "sunset", "offsetMinutes": -30}, actions=[{"type": "panel", "message": "soon"}])
    after = house.add(trigger={"type": "sun", "event": "sunset", "offsetMinutes": 10}, actions=[{"type": "panel", "message": "dark"}])
    fired_at = {}
    for minute in range(1, 6 * 60):
        if minute == 5 * 60:  # sunset: HA moves next_setting to tomorrow
            house.set("sun.sun", "below_horizon")
            house.states["sun.sun"]["attributes"] = {**house.states["sun.sun"]["attributes"], "next_setting": (START + timedelta(hours=29)).isoformat()}
        for rule_id in house.tick():
            fired_at.setdefault(rule_id, []).append(minute)
    assert fired_at[before["id"]] == [4 * 60 + 30]
    assert fired_at[after["id"]] == [5 * 60 + 10]


def test_conditions_mode_time_state_sun(tmp_path):
    house = House(tmp_path)
    rule = house.add(
        trigger={"type": "state", "entityId": GARAGE, "to": "open"},
        conditions=[
            {"type": "mode", "modes": ["home", "guest"]},
            {"type": "time", "after": "11:00", "before": "13:00"},
            {"type": "state", "entityId": FRONT, "state": "unlocked"},
            {"type": "sun", "sun": "up"},
        ],
        actions=[{"type": "notify", "message": "Garage opened"}],
    )
    house.tick()
    house.set(GARAGE, "open")
    house.tick()
    assert house.alerts == [("Test", "Garage opened")]
    house.mode = "away"
    house.set(GARAGE, "closed")
    house.tick()
    house.set(GARAGE, "open")
    house.tick()
    assert len(house.alerts) == 1
    assert house.engine.last_runs[rule["id"]]["ok"] is True


def test_wait_action_runs_the_rest_later(tmp_path):
    house = House(tmp_path)
    house.add(
        trigger={"type": "state", "entityId": GARAGE, "to": "closed"},
        actions=[
            {"type": "service", "entityId": PANTRY_LIGHT, "service": "turn_off"},
            {"type": "wait", "minutes": 3},
            {"type": "service", "entityId": FRONT, "service": "lock"},
        ],
    )
    house.set(GARAGE, "open")
    house.tick()
    house.set(GARAGE, "closed")
    house.tick()
    assert house.calls == [f"light.turn_off {PANTRY_LIGHT}"]
    house.tick()
    house.tick()
    assert len(house.calls) == 1
    house.tick()
    assert house.calls[-1] == f"lock.lock {FRONT}"


def test_unlock_and_garage_open_are_refused():
    base = {"name": "Bad", "trigger": {"type": "mode", "mode": "home"}}
    with pytest.raises(rules.RuleError, match="unlock"):
        rules.validate_rule({**base, "actions": [{"type": "service", "entityId": FRONT, "service": "unlock"}]})
    with pytest.raises(rules.RuleError, match="unlock"):
        rules.validate_rule({**base, "actions": [{"type": "service", "entityId": FRONT, "service": "open"}]})
    with pytest.raises(rules.RuleError, match="garage"):
        rules.validate_rule({**base, "actions": [{"type": "service", "entityId": GARAGE, "service": "open_cover"}]})
    with pytest.raises(rules.RuleError):
        rules.validate_rule({**base, "actions": [{"type": "service", "entityId": GARAGE, "service": "toggle"}]})
    assert rules.validate_rule({**base, "actions": [{"type": "service", "entityId": GARAGE, "service": "close_cover"}]})
    # Checked again at run time against the device itself.
    assert rules.refusal("cover", "open_cover", "cover.side", {"attributes": {"device_class": "garage"}})


def test_api_refuses_unlock_and_caps_rules(tmp_path):
    house = House(tmp_path)
    app = FastAPI()
    app.include_router(rules.build_router(house.engine))
    client = TestClient(app)
    bad = client.post("/api/rules", json={"name": "x", "trigger": {"type": "mode", "mode": "away"}, "actions": [{"type": "service", "entityId": FRONT, "service": "unlock"}]})
    assert bad.status_code == 422 and "unlock" in bad.json()["detail"]
    good = {"name": "x", "trigger": {"type": "mode", "mode": "away"}, "actions": [{"type": "service", "entityId": FRONT, "service": "lock"}]}
    for _ in range(rules.MAX_RULES):
        assert client.post("/api/rules", json=good).status_code == 200
    assert client.post("/api/rules", json=good).status_code == 422
    listed = client.get("/api/rules").json()["rules"]
    assert len(listed) == rules.MAX_RULES and listed[0]["enabled"] is False
    assert client.put(f"/api/rules/{listed[0]['id']}/enabled", json={"enabled": True}).json()["enabled"] is True
    assert client.delete(f"/api/rules/{listed[0]['id']}").status_code == 200


def test_templates_are_added_disabled(tmp_path):
    house = House(tmp_path)
    app = FastAPI()
    app.include_router(rules.build_router(house.engine))
    client = TestClient(app)
    for template in client.get("/api/rules/templates").json()["templates"]:
        body = {"entityIds": [PANTRY_LIGHT]} if template.get("needsLights") else None
        response = client.post(f"/api/rules/templates/{template['id']}", json=body)
        assert response.status_code == 200, response.text
        assert response.json()["enabled"] is False
    assert client.post("/api/rules/templates/welcome-home", json={}).status_code == 422


def test_at_most_once_per_minute(tmp_path):
    house = House(tmp_path)
    pantry_rule(house, minutes=0)
    house.tick()
    house.set(PANTRY_DOOR, "off")
    house.tick(0.25)
    house.set(PANTRY_DOOR, "on")
    house.tick(0.25)
    house.set(PANTRY_DOOR, "off")
    house.tick(0.25)
    assert len(house.calls) == 1
    house.set(PANTRY_DOOR, "on")
    house.tick(0.5)
    house.set(PANTRY_DOOR, "off")
    house.tick(0.5)
    assert len(house.calls) == 2


def test_missing_entity_is_broken_and_others_still_run(tmp_path):
    house = House(tmp_path)
    gone = house.add(trigger={"type": "state", "entityId": "binary_sensor.gone", "to": "on"}, actions=[{"type": "panel", "message": "x"}])
    pantry_rule(house, minutes=0)
    house.tick()
    house.set(PANTRY_DOOR, "off")
    house.tick()
    assert "binary_sensor.gone" in house.engine.broken[gone["id"]]
    assert house.calls == [f"light.turn_off {PANTRY_LIGHT}"]
    assert next(item for item in house.engine.describe() if item["id"] == gone["id"])["broken"]


def test_mode_trigger_and_set_mode_action(tmp_path):
    house = House(tmp_path)
    house.add(trigger={"type": "mode", "mode": "night"}, actions=[{"type": "service", "entityId": FRONT, "service": "lock"}])
    house.add(trigger={"type": "time", "at": "12:03", "weekdays": []}, actions=[{"type": "mode", "mode": "night"}])
    house.tick()
    house.tick()
    house.tick()  # 12:03 sets night
    assert house.mode == "night" and house.calls == []
    house.tick()
    assert house.calls == [f"lock.lock {FRONT}"]


def test_everyone_left_and_first_home_with_departure_check(tmp_path):
    house = House(tmp_path)
    welcome = house.add(trigger={"type": "presence", "event": "first_home"}, actions=[{"type": "service", "entityId": PANTRY_LIGHT, "service": "turn_on"}])
    house.tick()
    house.set(PHONE, "not_home")
    for _ in range(9):
        house.tick()
    assert house.alerts == []  # a short drop-off is not a departure
    house.tick()
    house.tick()
    assert house.alerts and house.alerts[0][0] == "Everyone left"
    assert "Front door unlocked" in house.alerts[0][1] and "Pantry light on" in house.alerts[0][1]
    kinds = [event["kind"] for event in house.engine.presence.events]
    assert kinds[:2] == ["everyone_left", "left"]
    house.set(PHONE, "home")
    assert welcome["id"] in house.tick()
    assert house.engine.presence.events[0]["kind"] == "first_home"
    assert house.engine.presence.events[0]["text"].startswith("Anil's iPhone was first home at")


def test_no_arrival_on_first_look(tmp_path):
    presence = arrivals.Presence(tmp_path / "p.json")
    assert presence.observe([row(PHONE, "home")], (PHONE,), 0.0, UTC) == []


def test_departure_check_can_be_switched_off(tmp_path):
    house = House(tmp_path)
    house.engine.set_settings(False)
    house.tick()
    house.set(PHONE, "not_home")
    for _ in range(12):
        house.tick()
    assert house.alerts == []


def test_rules_survive_a_restart(tmp_path):
    house = House(tmp_path)
    rule = pantry_rule(house)
    again = rules.RuleEngine(tmp_path / "rules.json", house.call, house.notify, house.set_mode, lambda: "home", lambda: (), post_message=None)
    assert again.find(rule["id"]) == rule


def test_a_wait_survives_a_restart(tmp_path):
    house = House(tmp_path)
    house.add(
        trigger={"type": "state", "entityId": GARAGE, "to": "closed"},
        actions=[{"type": "wait", "minutes": 3}, {"type": "service", "entityId": FRONT, "service": "lock"}],
    )
    house.set(GARAGE, "open")
    house.tick()
    house.set(GARAGE, "closed")
    house.tick()
    assert house.calls == []
    now, states = house.now, house.states
    restarted = House(tmp_path)
    restarted.now, restarted.states = now, states
    assert restarted.engine.describe()[0]["waitingUntil"] is not None
    restarted.tick()
    restarted.tick()
    assert restarted.calls == []
    restarted.tick()
    assert restarted.calls == [f"lock.lock {FRONT}"]
    assert restarted.engine.describe()[0]["waitingUntil"] is None


def test_a_long_overdue_wait_is_dropped_after_a_restart(tmp_path):
    house = House(tmp_path)
    house.add(
        trigger={"type": "state", "entityId": GARAGE, "to": "closed"},
        actions=[{"type": "wait", "minutes": 3}, {"type": "notify", "message": "Closed a while ago"}],
    )
    house.set(GARAGE, "open")
    house.tick()
    house.set(GARAGE, "closed")
    house.tick()
    restarted = House(tmp_path)
    restarted.now, restarted.states = house.now + timedelta(hours=3), house.states
    restarted.tick()
    assert restarted.alerts == []
    assert "offline" in restarted.engine.describe()[0]["lastRun"]["text"]


def test_everyone_left_rule_and_departure_check_alert_once(tmp_path):
    house = House(tmp_path)
    house.engine.add(rules.rule_from_template("everyone-left") | {"enabled": True})
    house.tick()
    house.set(PHONE, "not_home")
    for _ in range(12):
        house.tick()
    assert len(house.alerts) == 1
    assert "Front door" in house.alerts[0][1]


def test_departure_check_still_alerts_when_the_rule_does_not_fire(tmp_path):
    house = House(tmp_path)
    house.engine.add(rules.rule_from_template("everyone-left") | {"enabled": True})
    house.set(FRONT, "locked")  # nothing unlocked or open, so the rule's condition fails
    house.set(PANTRY_DOOR, "off")
    house.tick()
    house.set(PHONE, "not_home")
    for _ in range(12):
        house.tick()
    assert [title for title, _ in house.alerts] == ["Everyone left"]
    assert "Pantry light on" in house.alerts[0][1]

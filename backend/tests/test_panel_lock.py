import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app import dashboard_config, main, panel_lock
from app.main import app, get_client, require_configuration


class FakeClient:
    async def call_service(self, domain, service, data):
        return [{"domain": domain, "service": service, "data": data}]

    async def states(self):
        return []


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def lock(tmp_path, monkeypatch):
    clock = Clock()
    keeper = panel_lock.PanelLock(tmp_path / "panel-lock.json", clock)
    keeper.clock = clock
    monkeypatch.setattr(panel_lock, "keeper", keeper)
    monkeypatch.setattr(dashboard_config, "_storage_path", lambda: tmp_path / "dashboard-config.json")
    mode = {"mode": "home"}
    states = {"cover.ratgdov_door": {"attributes": {"device_class": "garage"}}, "cover.office_blind": {"attributes": {"device_class": "shade"}}}

    async def state(entity_id):
        return states[entity_id]

    monkeypatch.setattr(panel_lock, "_mode_source", lambda: mode["mode"])
    monkeypatch.setattr(panel_lock, "_state_source", state)
    keeper.mode = mode
    return keeper


@pytest.fixture
def client():
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[get_client] = FakeClient
    app.dependency_overrides[require_configuration] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


def unlock(client, pin="2468"):
    response = client.post("/api/pin/verify", json={"pin": pin})
    assert response.status_code == 200
    return {"X-Panel-Unlock": response.json()["token"]}


# --- hashing, tokens, rate limit -----------------------------------------------------------

def test_pin_is_stored_hashed_and_never_in_config(lock, client):
    assert client.put("/api/pin", json={"pin": "2468"}).status_code == 200
    stored = json.loads(lock.path.read_text())
    assert "2468" not in lock.path.read_text()
    assert len(stored["salt"]) == 32 and len(stored["hash"]) == 64
    assert "2468" not in client.get("/api/config").text
    status = client.get("/api/pin").json()
    assert status["pinSet"] is True and "hash" not in status and "secret" not in status


def test_pin_format_is_checked(lock, client):
    for bad in ("123", "123456789", "12a4", ""):
        assert client.put("/api/pin", json={"pin": bad}).status_code == 422
    assert lock.pin_set() is False


def test_changing_needs_the_current_pin(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    assert client.put("/api/pin", json={"pin": "1357"}).status_code == 403
    assert client.put("/api/pin", json={"pin": "1357", "currentPin": "0000"}).status_code == 403
    assert client.put("/api/pin", json={"pin": "1357", "currentPin": "2468"}).status_code == 200
    assert client.post("/api/pin/verify", json={"pin": "2468"}).status_code == 403
    assert client.post("/api/pin/verify", json={"pin": "1357"}).status_code == 200


def test_token_expires_after_five_minutes_and_lock_now_voids_it(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    headers = unlock(client)
    assert client.get("/api/pin", headers=headers).json()["unlocked"] is True
    lock.clock.now += panel_lock.TOKEN_TTL_S - 1
    assert lock.token_expires(headers["X-Panel-Unlock"]) is not None
    lock.clock.now += 2
    assert lock.token_expires(headers["X-Panel-Unlock"]) is None
    headers = unlock(client)
    client.post("/api/pin/lock")
    assert client.get("/api/pin", headers=headers).json()["unlocked"] is False


def test_forged_token_is_refused(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    token = unlock(client)["X-Panel-Unlock"]
    expires, epoch, signature = token.split(".")
    forged = f"{int(expires) + 9999}.{epoch}.{signature}"
    assert lock.token_expires(forged) is None
    assert lock.token_expires("nonsense") is None


def test_five_wrong_pins_lock_the_pad_and_the_wait_grows(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    for tries_left in (4, 3, 2, 1):
        response = client.post("/api/pin/verify", json={"pin": "0000"})
        assert response.status_code == 403 and response.json()["triesLeft"] == tries_left
    response = client.post("/api/pin/verify", json={"pin": "0000"})
    assert response.status_code == 429 and response.json()["retryAfter"] == 60
    # Even the right PIN waits out the lockout.
    assert client.post("/api/pin/verify", json={"pin": "2468"}).status_code == 429
    lock.clock.now += 61
    for _ in range(5):
        response = client.post("/api/pin/verify", json={"pin": "0000"})
    assert response.status_code == 429 and response.json()["retryAfter"] == 120
    lock.clock.now += 121
    assert client.post("/api/pin/verify", json={"pin": "2468"}).status_code == 200
    assert json.loads(lock.path.read_text())["lockouts"] == 0


def test_removing_needs_the_pin(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    assert client.post("/api/pin/remove", json={"pin": "1111"}).status_code == 403
    assert client.post("/api/pin/remove", json={"pin": "2468"}).json()["pinSet"] is False


# --- enforcement ---------------------------------------------------------------------------

def test_nothing_changes_without_a_pin(lock, client):
    assert client.post("/api/services/lock/unlock", json={"entity_id": "lock.front_door"}).status_code == 200
    assert client.post("/api/services/cover/open_cover", json={"entity_id": "cover.garage_door"}).status_code == 200
    assert client.put("/api/config", json={"energyRatePerKwh": 0.2}).status_code == 200


@pytest.mark.parametrize("domain,service,data,area", [
    ("lock", "unlock", {"entity_id": "lock.front_door"}, "locks"),
    ("lock", "open", {"entity_id": "lock.front_door"}, "locks"),
    ("homeassistant", "turn_off", {"entity_id": "lock.front_door"}, "locks"),
    ("homeassistant", "toggle", {"entity_id": ["light.x", "lock.front_door"]}, "locks"),
    ("cover", "open_cover", {"entity_id": "cover.ratgdov_door"}, "garage"),
    ("cover", "toggle", {"entity_id": "cover.garage_door"}, "garage"),
    ("cover", "set_cover_position", {"entity_id": "cover.ratgdov_door", "position": 40}, "garage"),
    ("cover", "open_cover", {"area_id": "garage"}, "garage"),
    ("siren", "turn_on", {"entity_id": "siren.hallway"}, "alarm"),
])
def test_guarded_calls_need_the_pin(lock, client, domain, service, data, area):
    client.put("/api/pin", json={"pin": "2468"})
    response = client.post(f"/api/services/{domain}/{service}", json=data)
    assert response.status_code == 401
    assert response.json() == {"detail": "pin_required", "area": area}
    assert client.post(f"/api/services/{domain}/{service}", json=data, headers=unlock(client)).status_code == 200


@pytest.mark.parametrize("domain,service,data", [
    ("lock", "lock", {"entity_id": "lock.front_door"}),
    ("cover", "close_cover", {"entity_id": "cover.ratgdov_door"}),
    ("cover", "set_cover_position", {"entity_id": "cover.ratgdov_door", "position": 0}),
    ("homeassistant", "turn_on", {"entity_id": "lock.front_door"}),
    ("cover", "open_cover", {"entity_id": "cover.office_blind"}),
    ("light", "turn_on", {"entity_id": "light.kitchen"}),
    ("siren", "turn_off", {"entity_id": "siren.hallway"}),
])
def test_locking_closing_and_ordinary_calls_are_never_blocked(lock, client, domain, service, data):
    client.put("/api/pin", json={"pin": "2468"})
    lock.mode["mode"] = "guest"
    assert client.post(f"/api/services/{domain}/{service}", json=data).status_code == 200


def test_locking_and_closing_pass_even_with_the_child_lock(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    client.put("/api/pin/settings", json={"childLock": True}, headers=unlock(client))
    assert client.post("/api/services/lock/lock", json={"entity_id": "lock.front_door"}).status_code == 200
    assert client.post("/api/services/cover/close_cover", json={"entity_id": "cover.ratgdov_door"}).status_code == 200


def test_area_toggles(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    assert client.post("/api/services/script/turn_on", json={"entity_id": "script.movie"}).status_code == 200  # routines off by default
    response = client.put("/api/pin/settings", json={"areas": {"routines": True, "locks": False}})
    assert response.status_code == 401  # changing what is guarded always needs the PIN
    client.put("/api/pin/settings", json={"areas": {"routines": True, "locks": False}}, headers=unlock(client))
    assert client.post("/api/services/script/turn_on", json={"entity_id": "script.movie"}).json()["area"] == "routines"
    assert client.post("/api/actions/night-mode", json={"confirm": True}).json()["area"] == "routines"
    assert client.post("/api/actions/secure-house", json={"confirm": True}).json()["area"] == "routines"
    assert client.post("/api/services/lock/unlock", json={"entity_id": "lock.front_door"}).status_code == 200


def test_settings_writes_are_guarded(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    assert client.put("/api/config", json={"energyRatePerKwh": 0.2}).json() == {"detail": "pin_required", "area": "settings"}
    assert client.delete("/api/config").status_code == 401
    headers = unlock(client)
    assert client.put("/api/config", json={"energyRatePerKwh": 0.2}, headers=headers).status_code == 200
    client.put("/api/pin/settings", json={"areas": {"settings": False}}, headers=headers)
    assert client.put("/api/config", json={"energyRatePerKwh": 0.3}).status_code == 200


def test_guest_mode_guards_every_area_and_leaving_it(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    headers = unlock(client)
    client.put("/api/pin/settings", json={"areas": {area: False for area in panel_lock.AREAS}}, headers=headers)
    assert client.post("/api/services/lock/unlock", json={"entity_id": "lock.front_door"}).status_code == 200
    lock.mode["mode"] = "guest"
    assert client.get("/api/pin").json()["guarded"] == list(panel_lock.AREAS)
    assert client.post("/api/services/lock/unlock", json={"entity_id": "lock.front_door"}).status_code == 401
    assert client.put("/api/config", json={"energyRatePerKwh": 0.2}).status_code == 401
    assert client.post("/api/modes", json={"mode": "home"}).json() == {"detail": "pin_required", "area": "guest"}


def test_leaving_guest_passes_the_guard_once_unlocked(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    lock.mode["mode"] = "guest"
    asyncio.run(panel_lock.guard_mode_change(FakeRequest({"mode": "guest"}), None))  # staying a guest is fine
    asyncio.run(panel_lock.guard_mode_change(FakeRequest({"mode": "home"}), unlock(client)["X-Panel-Unlock"]))
    with pytest.raises(panel_lock.PinRequired):
        asyncio.run(panel_lock.guard_mode_change(FakeRequest({"mode": "home"}), None))


def test_child_lock_guards_every_control(lock, client):
    client.put("/api/pin", json={"pin": "2468"})
    client.put("/api/pin/settings", json={"childLock": True}, headers=unlock(client))
    assert client.post("/api/services/light/turn_on", json={"entity_id": "light.kitchen"}).json() == {"detail": "pin_required", "area": "panel"}
    assert client.post("/api/services/light/turn_on", json={"entity_id": "light.kitchen"}, headers=unlock(client)).status_code == 200
    # Removing the PIN switches the child lock off with it.
    client.post("/api/pin/remove", json={"pin": "2468"})
    assert client.get("/api/pin").json()["childLock"] is False


def test_unknown_cover_counts_as_garage(lock, monkeypatch):
    async def broken(_):
        raise RuntimeError("down")
    monkeypatch.setattr(panel_lock, "_state_source", broken)
    lock.set_pin("2468", None)
    assert asyncio.run(panel_lock.service_area("cover", "open_cover", {"entity_id": "cover.mystery"})) == "garage"


class FakeRequest:
    def __init__(self, body):
        self._body = body

    async def json(self):
        return self._body


def test_main_wires_the_guard():
    routes = {getattr(route, "path", ""): route for route in main.app.routes}
    assert "/api/pin/verify" in routes


# --- rules and holiday lights ---------------------------------------------------------------

def test_rule_and_holiday_light_changes_need_the_pin(lock, client, tmp_path):
    from fastapi import FastAPI

    from app import holiday_lights, rules

    async def no_call(*_):
        return None

    async def states():
        return []

    async def now():
        from datetime import datetime, timezone
        return datetime(2026, 12, 16, 18, 0, tzinfo=timezone.utc)

    engine = rules.RuleEngine(tmp_path / "rules.json", no_call, no_call, no_call, lambda: "home", lambda: (), presence_path=tmp_path / "p.json", post_message=None)
    lights = holiday_lights.HolidayLights(tmp_path / "holiday.json", no_call, lambda: {})
    small = FastAPI()
    small.add_exception_handler(panel_lock.PinRequired, panel_lock.pin_required_handler)
    small.include_router(rules.build_router(engine))
    small.include_router(holiday_lights.build_router(lights, states, now, lambda: 0.15))
    api = TestClient(small)
    rule = {"name": "x", "trigger": {"type": "mode", "mode": "away"}, "actions": [{"type": "notify", "message": "hi"}]}

    # No PIN set: nothing changes.
    created = api.post("/api/rules", json=rule)
    assert created.status_code == 200
    rule_id = created.json()["id"]

    client.put("/api/pin", json={"pin": "2468"})
    refused = api.post("/api/rules", json=rule)
    assert refused.status_code == 401 and refused.json() == {"detail": "pin_required", "area": "settings"}
    assert api.put(f"/api/rules/{rule_id}/enabled", json={"enabled": True}).status_code == 401
    assert api.delete(f"/api/rules/{rule_id}").status_code == 401
    assert api.put("/api/rules/settings", json={"departureCheck": False}).status_code == 401
    assert api.put("/api/holiday-lights", json={"enabled": False}).status_code == 401
    assert api.post("/api/holiday-lights/members", json={"entityId": "switch.tree"}).status_code == 401
    # Reading is never guarded, and "routines" (run now, skip tonight) is off by default.
    assert api.get("/api/rules").status_code == 200
    assert api.get("/api/holiday-lights").status_code == 200
    assert api.post(f"/api/rules/{rule_id}/run").status_code == 200
    assert api.post("/api/holiday-lights/skip", json={"skip": True}).status_code == 200

    headers = unlock(client)
    assert api.post("/api/rules", json=rule, headers=headers).status_code == 200
    assert api.delete(f"/api/rules/{rule_id}", headers=headers).status_code == 200

    # The child lock guards the everyday ones too.
    client.put("/api/pin/settings", json={"childLock": True}, headers=headers)
    assert api.post("/api/holiday-lights/skip", json={"skip": False}).status_code == 401

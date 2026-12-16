import asyncio
import time

from app import heartbeat
from app import system_status as ss

NOW = 1_800_000_000.0


def entity(entity_id, state, **attributes):
    return {"entity_id": entity_id, "state": state, "attributes": attributes}


STATES = [
    entity("update.home_assistant_core_update", "on", installed_version="2026.12.2", latest_version="2026.12.3", title="Home Assistant Core"),
    entity("update.home_assistant_supervisor_update", "off", installed_version="2026.12.2", latest_version="2026.12.2"),
    entity("update.hatch_card", "on", installed_version="1.9.0", latest_version="1.23.1", friendly_name="Hatch card"),
    entity("update.master_bedroom_hatch_8dd788_firmware", "on", device_class="firmware", friendly_name="Hatch 8dd788 Firmware", title="Hatch Rest (ESPHome)"),
    entity("update.mushroom_update", "off"),
    entity("sensor.guest_bedroom_sensor_battery", "10", device_class="battery", unit_of_measurement="%", friendly_name="Guest bedroom sensor Battery"),
    entity("sensor.attic_sensor_battery", "19", device_class="battery", unit_of_measurement="%", friendly_name="Attic sensor Battery"),
    entity("sensor.nursery_sensor_battery", "100", device_class="battery", unit_of_measurement="%"),
    entity("sensor.alexs_iphone_battery_level", "5", device_class="battery", unit_of_measurement="%"),
    entity("binary_sensor.pantry_battery", "on", device_class="battery", friendly_name="Pantry Battery"),
    entity("light.porch", "unavailable", friendly_name="Porch light"),
    entity("sensor.porch_signal", "unavailable", friendly_name="Porch light Signal"),
    entity("switch.old_plug", "unavailable", friendly_name="Old plug"),
    entity("switch.lamp", "on", friendly_name="Lamp"),
    entity("binary_sensor.hub_status", "off", device_class="connectivity", friendly_name="Hub status"),
    entity("binary_sensor.roborock_mop_attached", "off", device_class="connectivity"),
    entity("light.orphan", "unavailable"),
]

REGISTRY = {"entities": {
    "light.porch": {"deviceId": "d-porch"},
    "sensor.porch_signal": {"deviceId": "d-porch", "category": "diagnostic"},
    "switch.old_plug": {"deviceId": "d-old"},
    "switch.lamp": {"deviceId": "d-lamp"},
    "binary_sensor.hub_status": {"deviceId": "d-hub"},
}}


def inputs(**changes):
    base = dict(
        states=STATES, registry=REGISTRY, about={"version": "2.0.0", "releasedOn": "2026-12-20"},
        health={"home_assistant": {"configured": True, "connected": True, "auth_failed": False}},
        ha_config={"version": "2026.12.2"},
        discovery={"lastError": None, "pending": [{"key": "x"}], "tiles": [], "offline": {"switch.old_plug": NOW - 30 * 86400}},
        history_oldest=NOW - 10 * 86400, disk=(32_000_000_000, 10_000_000_000, 22_000_000_000),
        files=[{"name": "discovery.json", "bytes": 2048}, {"name": "salt-log.json", "bytes": 512}],
        beats={name: NOW - 30 for name in heartbeat.EXPECTED_EVERY_S}, tile_ids={"light.porch"}, ignored=set(), now=NOW, started_at=NOW - 3600,
    )
    base.update(changes)
    return ss.Inputs(**base)


def test_summary_lists_what_needs_attention():
    page = ss.summarize(inputs())
    assert page["versions"]["core"] == {"installed": "2026.12.2", "latest": "2026.12.3", "updateAvailable": True}
    assert page["systemUpdates"] == ["Home Assistant"]
    assert [row["name"] for row in page["updates"]] == ["Home Assistant Core", "Hatch Rest (ESPHome)", "Hatch card"]
    assert [row["name"] for row in page["batteries"]] == ["Guest bedroom sensor", "Attic sensor", "Pantry"]
    recent = page["offline"]["recent"]
    assert [row["name"] for row in recent] == ["Porch light", "Hub status"]
    assert recent[0]["onDashboard"] and recent[1]["reason"] == "disconnected"
    assert [row["name"] for row in page["offline"]["longOffline"]] == ["Old plug"]
    assert page["recorder"]["days"] == 10.0 and page["recorder"]["short"] is True
    assert page["discovery"] == {"available": True, "lastError": None, "pending": 1, "tiles": 0}
    assert page["storage"]["ownBytes"] == 2560
    assert [item["id"] for item in page["attention"]] == ["updates", "offline", "batteries"]
    assert page["headline"] == "3 things need attention"


def test_all_normal():
    quiet = [row for row in STATES if row["state"] not in ("on", "unavailable") or row["entity_id"] == "switch.lamp"]
    quiet = [row for row in quiet if not row["entity_id"].endswith("_battery") or row["state"] == "100"]
    quiet = [row for row in quiet if row["entity_id"] != "binary_sensor.hub_status"]
    page = ss.summarize(inputs(states=quiet))
    assert page["attention"] == [] and page["headline"] == "All systems normal"


def test_connection_discovery_disk_and_loops():
    page = ss.summarize(inputs(
        states=[], states_failed=True,
        health={"home_assistant": {"configured": True, "connected": False, "auth_failed": False}},
        discovery={"lastError": "timeout", "pending": [], "tiles": []},
        disk=(32_000_000_000, 31_800_000_000, 200_000_000),
        beats={"house_watch": NOW - 1000},
        history_oldest=None,
    ))
    ids = [item["id"] for item in page["attention"]]
    assert ids == ["connection", "discovery", "disk", "loops"]
    assert page["headline"] == "4 things need attention"
    late = {row["name"]: row["late"] for row in page["loops"]}
    assert late["house_watch"] is True and late["discovery"] is True
    assert page["recorder"]["days"] is None
    one = ss.summarize(inputs(health={"home_assistant": {"configured": True, "connected": True, "auth_failed": True}}, states=[]))
    assert one["attention"][0]["text"] == "Home Assistant is refusing the panel's token"


def test_device_name_and_history_parsing():
    assert ss._device_name([entity("a.a", "x", friendly_name="Porch light Button 1"), entity("a.b", "x", friendly_name="Porch light Battery")]) == "Porch light"
    rows = [[{"entity_id": "sun.sun", "state": "below_horizon", "last_changed": "2026-12-01T23:31:00+00:00"}, {"state": "above_horizon"}]]
    assert ss.oldest_history_point(rows) == 1796167860.0
    assert ss.oldest_history_point([]) is None


def test_data_files_and_tiles(tmp_path):
    (tmp_path / "a.json").write_text("{}")
    (tmp_path / "b.jsonl").write_text("1\n2\n")
    (tmp_path / "c.txt").write_text("no")
    assert [row["name"] for row in ss.data_files(tmp_path)] == ["b.jsonl", "a.json"]
    assert ss.disk_usage(tmp_path) is not None
    tiles = ss.tile_ids_from({"sections": [{"tiles": [{"entityId": "light.a"}]}]}, {"tiles": [{"entityId": "light.b"}, {"entityId": "light.c"}], "hidden": ["light.c"]})
    assert tiles == {"light.a", "light.b"}


def test_router_caches_and_survives_failures(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    calls = {"states": 0}

    async def states():
        calls["states"] += 1
        return STATES

    async def broken():
        raise ConnectionError("down")

    class Response:
        status_code = 200

        def json(self):
            return [[{"last_changed": "2026-12-01T00:00:00+00:00"}]]

    async def raw_get(path):
        assert "skip_initial_state" in path and "%2B" in path
        return Response()

    sources = ss.Sources(
        get_states=states, get_registry=broken, get_about=lambda: {"version": "2.0.0"},
        get_health=lambda: asyncio.sleep(0, {"home_assistant": {"configured": True, "connected": True}}),
        get_ha_config=broken, get_discovery=lambda: {"pending": [], "tiles": []}, get_overrides=lambda: {},
        raw_get=raw_get, data_dir=tmp_path,
    )
    app = FastAPI()
    app.include_router(ss.build_router(sources))
    client = TestClient(app)
    first = client.get("/api/system").json()
    assert first["versions"]["addon"] == {"version": "2.0.0"}
    assert first["recorder"]["days"] > 0
    client.get("/api/system")
    assert calls["states"] == 1
    client.get("/api/system", params={"fresh": "true"})
    assert calls["states"] == 2
    assert time.time() - first["checkedAt"] < 60

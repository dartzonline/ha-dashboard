"""Which hub and radio each device is drawn on."""

from app import network_mesh


def row(device, area=None):
    return {"deviceId": device, "areaId": area, "disabled": False}


STATES = [
    {"entity_id": "device_tracker.phone", "state": "home", "attributes": {"ip": "10.0.0.5", "mac": "AA", "friendly_name": "Phone"}},
    {"entity_id": "device_tracker.gone", "state": "not_home", "attributes": {"ip": "10.0.0.6"}},
    {"entity_id": "device_tracker.box", "state": "home", "attributes": {"ip": "10.0.0.7", "mac": "BB", "friendly_name": "box-77"}},
    {"entity_id": "binary_sensor.hub", "state": "on"},
    {"entity_id": "lock.front", "state": "locked"},
    {"entity_id": "light.porch", "state": "off"},
    {"entity_id": "sensor.attic", "state": "50"},
    {"entity_id": "sensor.dead", "state": "unavailable"},
    {"entity_id": "binary_sensor.leak", "state": "off"},
    {"entity_id": "light.plug", "state": "on"},
]
ENTITIES = {
    "binary_sensor.hub": row("h"), "lock.front": row("l", "hall"), "light.porch": row("p"), "sensor.attic": row("a"),
    "sensor.dead": row("d"), "binary_sensor.leak": row("w"), "light.plug": row("m"),
}
ORIGINS = {key: "matter" if key in ("binary_sensor.leak", "light.plug") else "hubitat" for key in ENTITIES}
DEVICES = {
    "h": {"name": "Hubitat Elevation", "macs": ["bb"]},
    "l": {"name": "Front lock", "model": "Generic Z-Wave Lock", "via": "h"},
    "p": {"name": "Porch", "model": "Generic Zigbee Switch", "via": "h"},
    "a": {"name": "Attic", "model": "Virtual thing"},
    "w": {"name": "Leak", "manufacturer": "Aqara", "via": "g"},
    "g": {"name": "Camera Hub"},
    "m": {"name": "Plug", "manufacturer": "Somebody"},
}


def test_each_device_hangs_off_its_hub_by_its_radio():
    found = {node["id"]: node for node in network_mesh.build(STATES, ENTITIES, DEVICES, ORIGINS, {"hall": "Hall"})["nodes"]}
    assert (found["device_tracker.box"]["kind"], found["device_tracker.box"]["name"]) == ("hub", "Hubitat Elevation")
    assert [(found[key]["link"], found[key]["parent"]) for key in ("l", "p", "a", "w")] == [
        ("zwave", "device_tracker.box"), ("zigbee", "device_tracker.box"), ("hub", "device_tracker.box"), ("zigbee", "g"),
    ]
    assert found["l"]["area"] == "Hall"
    assert "d" not in found and "device_tracker.gone" not in found
    assert "m" not in found  # a Matter plug on Wi-Fi is the router's


def test_no_address_leaves_and_the_registry_is_optional():
    result = network_mesh.build(STATES, {}, {}, {}, {})
    assert result["counts"] == {"wifi": 2}
    assert "10.0.0" not in str(result) and "'AA'" not in str(result)

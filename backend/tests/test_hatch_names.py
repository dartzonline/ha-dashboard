"""Gadgets that come back under a new name, and their parts that only look like lights."""

from app import discovery, hatch, house_watch, maintenance, modes


def light(entity_id):
    return {"entity_id": entity_id, "state": "on", "attributes": {}, "last_changed": "2026-12-25T00:00:00+00:00"}


def test_screens_and_status_lamps_are_never_switched_off():
    parts = ["light.den_show_screen", "light.bedroom_hatch_wi_fi_indicator", "light.bedroom_hatch_night_light"]
    assert all(house_watch.is_exempt_light(light(item)) for item in parts)
    assert modes.lights_to_switch_off([light(item) for item in [*parts, "light.kitchen"]]) == ["light.kitchen"]
    assert not hatch.is_gadget_part("light.screen_porch")


def test_a_gadget_is_offered_by_what_it_is_for():
    states = [light(item) for item in ("light.bedroom_hatch_clock_display", "light.bedroom_hatch_night_light", "light.den_show_screen")]
    states.append({"entity_id": "media_player.den_show_speaker", "state": "idle", "attributes": {}})
    registry = {"entities": {item["entity_id"]: {"deviceId": "hatch" if "hatch" in item["entity_id"] else "show"} for item in states}, "areas": {}}
    found = discovery.devices(states, registry)
    assert found["hatch"]["entityId"] == "light.bedroom_hatch_night_light"
    assert found["show"]["entityId"] == "media_player.den_show_speaker"


def test_the_salt_sensor_is_known_by_the_end_of_its_name_and_any_unit():
    states = [
        {"entity_id": "sensor.shed_salt_distance", "state": "1", "attributes": {"unit_of_measurement": "ft"}},
        {"entity_id": "sensor.shed_salt_level_percent", "state": "60", "attributes": {"unit_of_measurement": "%"}},
    ]
    found = maintenance.salt_status(states)
    assert (found["depthCm"], found["percent"], found["sensorFault"]) == (30.5, 61.3, False)
    assert maintenance.salt_status([{**item, "state": "unknown"} for item in states])["sensorFault"] is True

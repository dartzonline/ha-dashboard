"""The den display's picture cards: what each says, and the light behind it."""

from app import den_scenes


def states(**items):
    """`lock__front="locked"` or `(state, attributes)`."""
    found = {}
    for key, value in items.items():
        entity_id = key.replace("__", ".", 1)
        state, attributes = value if isinstance(value, tuple) else (value, {})
        found[entity_id] = {"entity_id": entity_id, "state": state, "attributes": attributes}
    return found


def car(**changes):
    base = {"sensor__ev_charging_connection_status": "connected", "sensor__ev_charging_status": "charging", "sensor__ev_battery": "44", "sensor__ev_estimated_charging_time": "476",
            "sensor__ev_target_battery_charge_level": "90", "sensor__ev_car_connection": "available", "sensor__ev_distance_to_empty_battery": ("24", {"unit_of_measurement": "km"})}
    return den_scenes.car_card(states(**(base | changes)))


def test_the_car_is_green_only_while_it_charges():
    charging = car()
    assert (charging["value"], charging["title"], charging["detail"]) == ("44", "Charging", "7 h 56 min left · 15 miles · stops at 90%")
    assert (charging["scene"]["light"], charging["scene"]["active"], charging["meter"]) == ("good", True, {"percent": 44, "target": 90})
    idle = {"sensor__ev_charging_status": "idle", "sensor__ev_charging_connection_status": "disconnected"}
    assert car(**idle)["scene"]["light"] == "off"
    low = car(**idle, sensor__ev_battery="9")
    assert (low["scene"]["light"], low["title"]) == ("warn", "Low, not plugged in")
    assert car(sensor__ev_charging_status="error")["scene"]["light"] == "danger"


def test_a_car_that_is_not_reporting_has_no_card():
    assert car(sensor__ev_battery="unavailable") is None
    assert car(sensor__ev_car_connection="unavailable_power_saving") is None
    assert den_scenes.car_card({}) is None


def test_the_thermostat_is_lit_only_while_it_works():
    def shown(action, state="heat"):
        return den_scenes.climate_card(states(climate__main=(state, {"current_temperature": 68.4, "temperature": 70, "hvac_action": action, "current_humidity": 47})))
    assert (shown("heating")["title"], shown("heating")["scene"]["light"]) == ("Heating to 70°", "heat")
    assert shown("cooling", "cool")["scene"]["shown"]["windows"] == "cool"
    assert (shown("idle")["value"], shown("idle")["title"], shown("idle")["scene"]["light"]) == ("68°", "Set to 70°, resting", "off")
    assert den_scenes.climate_card(states(climate__main="unavailable")) is None


def test_the_house_never_claims_to_be_locked_without_proof():
    calm = states(lock__front_door="locked", binary_sensor__pantry_door=("on", {"device_class": "door"}), lock__car="unlocked")
    assert (den_scenes.house_card(calm, [])["title"], den_scenes.house_card(calm, [])["scene"]["light"]) == ("Closed and locked", "off")
    assert den_scenes.house_card(calm, None) is None
    unsure = den_scenes.house_card(calm, [{"kind": "lock", "name": "Front door", "entityId": "lock.front_door"}])
    assert (unsure["title"], unsure["scene"]["light"], unsure["scene"]["shown"]["door"]) == ("Check 1 door", "warn", "unsure")
    opened = den_scenes.house_card(calm | states(cover__garage=("open", {"friendly_name": "Garage"})), [])
    assert (opened["title"], opened["detail"], opened["scene"]["light"], opened["scene"]["shown"]["garage"]) == ("1 open", "Garage", "danger", "open")


def test_the_robot_media_and_night_light_show_only_when_on():
    assert den_scenes.vacuum_card(states(vacuum__robo="docked")) is None
    assert den_scenes.vacuum_card(states(vacuum__robo="cleaning", sensor__robo_cleaning_progress="42"))["value"] == "42"
    assert den_scenes.vacuum_card(states(vacuum__robo="error"))["scene"]["light"] == "danger"
    song = {"media_title": "A song", "entity_picture": "/x"}
    assert den_scenes.media_card(states(media_player__hatch_speaker=("playing", song))) is None
    assert den_scenes.media_card(states(media_player__den=("playing", song)))["scene"]["shown"] == {"entity": "media_player.den"}
    lamp = den_scenes.night_light_card(states(light__room_hatch_1_night_light=("on", {"rgb_color": [255, 0, 0], "brightness": 51})))
    assert (lamp["detail"], lamp["scene"]["shown"]["glow"]) == ("20% bright", "#ff0000")


def test_own_pictures_are_used_and_the_kinds_take_turns():
    [with_one] = den_scenes.with_pictures([car(), None], {"car": {"version": 7, "cutout": True, "width": 1, "height": 1}})
    assert with_one["scene"]["picture"] == {"slot": "car", "version": 7, "cutout": True}
    assert den_scenes.with_pictures([car()], {"car": None})[0]["scene"] is None
    assert den_scenes.in_turn(["now"], ["a", "b", "c"], ["1"]) == ["now", "a", "1", "b", "c"]

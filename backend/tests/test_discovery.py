import asyncio

import pytest

from app import discovery


def entity(entity_id, name, state="on", **attributes):
    return {"entity_id": entity_id, "state": state, "attributes": {"friendly_name": name, **attributes}}


TREE = entity("switch.living_room_christmas_tree", "Livingroom Christmas tree", device_class="outlet")
TREE_FW = entity("update.living_room_christmas_tree_firmware", "Christmas tree Firmware")
LAMP = entity("light.office_lamp", "Office lamp")
RSSI = entity("sensor.office_lamp_signal", "Office lamp signal", "-40")


def registry(*rows):
    return {"entities": {entity_id: {"deviceId": device, "areaId": area, "category": category, "disabled": False, "hidden": False}
                         for entity_id, device, area, category in rows},
            "areas": {"living_room": "Living Room"}}


class House:
    def __init__(self, tmp_path):
        self.states = [LAMP, RSSI]
        self.registry = registry(("light.office_lamp", "dev-lamp", None, None), ("sensor.office_lamp_signal", "dev-lamp", None, "diagnostic"))
        self.sent = []
        self.discovery = discovery.Discovery(tmp_path / "discovery.json", self.get_states, self.get_registry, self.notify)

    async def get_states(self):
        return self.states

    async def get_registry(self):
        return self.registry

    async def notify(self, title, message):
        self.sent.append(message)

    def check(self):
        return asyncio.run(self.discovery.check_once(now=1.0))


def test_first_run_only_learns_what_is_there(tmp_path):
    house = House(tmp_path)
    assert house.check() == []
    assert house.discovery.snapshot()["pending"] == []


def test_new_device_is_proposed_once_with_its_main_entity(tmp_path):
    house = House(tmp_path)
    house.check()
    house.states = [LAMP, RSSI, TREE, TREE_FW]
    house.registry["entities"].update(registry(
        ("switch.living_room_christmas_tree", "dev-tree", "living_room", None),
        ("update.living_room_christmas_tree_firmware", "dev-tree", "living_room", "diagnostic"),
    )["entities"])
    house.registry["areas"] = {"living_room": "Living Room"}
    [found] = house.check()
    assert found["entityId"] == "switch.living_room_christmas_tree"
    assert (found["sectionId"], found["icon"], found["area"], found["festive"]) == ("lights", "sparkles", "Living Room", True)
    assert "Livingroom Christmas tree" in house.sent[0]
    assert house.check() == []


def test_approve_dismiss_and_remove(tmp_path):
    house = House(tmp_path)
    house.check()
    house.states = [LAMP, TREE]
    house.registry["entities"]["switch.living_room_christmas_tree"] = {"deviceId": "dev-tree", "areaId": None, "category": None, "disabled": False, "hidden": False}
    house.check()
    tile = asyncio.run(house.discovery.approve("dev-tree", "home", "Tree"))
    assert tile == {"entityId": "switch.living_room_christmas_tree", "label": "Tree", "kind": "toggle", "icon": "sparkles", "sectionId": "home"}
    snap = house.discovery.snapshot()
    assert snap["pending"] == [] and snap["tiles"] == [tile]
    asyncio.run(house.discovery.remove_tile("switch.living_room_christmas_tree"))
    assert house.discovery.snapshot()["tiles"] == []
    with pytest.raises(KeyError):
        asyncio.run(house.discovery.approve("dev-tree", "home"))


def test_unknown_page_is_refused(tmp_path):
    with pytest.raises(ValueError):
        asyncio.run(House(tmp_path).discovery.approve("x", "photos"))


def test_suggestions():
    assert discovery.suggest(entity("lock.back", "Back door"))["sectionId"] == "security"
    assert discovery.suggest(entity("switch.dryer_power", "Dryer power"))["sectionId"] == "appliances"
    assert discovery.suggest(entity("binary_sensor.hall_motion", "Hall", device_class="motion"))["icon"] == "scan"
    assert discovery.suggest(entity("sensor.ssid", "SSID")) is None


def test_offline_time_survives_and_clears(tmp_path):
    house = House(tmp_path)
    house.check()  # baseline at t=1, lamp seen
    house.states = [RSSI]
    asyncio.run(house.discovery.check_once(now=100.0))
    assert house.discovery.snapshot()["offline"] == {"light.office_lamp": 100.0}
    asyncio.run(house.discovery.check_once(now=200.0))
    assert house.discovery.snapshot()["offline"]["light.office_lamp"] == 100.0
    house.states = [{**LAMP, "state": "unavailable"}, RSSI]
    asyncio.run(house.discovery.check_once(now=300.0))
    assert house.discovery.snapshot()["offline"]["light.office_lamp"] == 100.0
    house.states = [LAMP, RSSI]
    asyncio.run(house.discovery.check_once(now=400.0))
    assert house.discovery.snapshot()["offline"] == {}


def test_hide_keep_and_undo(tmp_path):
    house = House(tmp_path)
    asyncio.run(house.discovery.hide("light.old"))
    asyncio.run(house.discovery.keep("light.other", days=1, now=0))
    snap = house.discovery.snapshot()
    assert snap["hidden"] == ["light.old"] and snap["keep"] == {"light.other": 86400}
    asyncio.run(house.discovery.hide("light.old", hidden=False))
    assert house.discovery.snapshot()["hidden"] == []

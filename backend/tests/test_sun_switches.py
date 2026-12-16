"""The old sunset switches now run as Holiday lights members; the behaviour must be unchanged."""

import asyncio
import json
from datetime import datetime

from app import holiday_lights, sun_switches

ONE, TWO = sun_switches.DEFAULT_SWITCHES


def test_defaults_and_overrides():
    assert sun_switches.switches_from_overrides({}) == [ONE, TWO]
    assert sun_switches.switches_from_overrides({"sunsetSwitches": ["switch.a", "light.b"]}) == ["switch.a"]


def test_migrated_lawn_plug_runs_from_sunset_to_sunrise(tmp_path):
    calls: list[tuple[str, str]] = []

    async def call(domain, service, data):
        calls.append((service, data["entity_id"]))

    keeper = holiday_lights.HolidayLights(tmp_path / "holiday.json", call, lambda: {})

    def look(sun, one, two, hour=20):
        calls.clear()
        states = [{"entity_id": entity_id, "state": state} for entity_id, state in (("sun.sun", sun), (ONE, one), (TWO, two))]
        asyncio.run(keeper.tick(states, datetime(2026, 12, 15, hour)))
        return calls

    assert look("below_horizon", "off", "on") == [("turn_on", ONE)]
    assert look("above_horizon", "on", "unavailable", 8) == [("turn_off", ONE)]
    assert look("above_horizon", "on", "on", 8) == [("turn_off", TWO)]  # owed until it is reachable
    assert look("above_horizon", "on", "off", 9) == []  # switched on by hand in daylight


def test_migration_uses_saved_sunset_switches_once(tmp_path):
    path = tmp_path / "holiday.json"
    keeper = holiday_lights.HolidayLights(path, None, lambda: {"sunsetSwitches": ["switch.tree"]})  # type: ignore[arg-type]
    group = keeper.group()
    assert [member["entityId"] for member in group["members"]] == ["switch.tree"]
    assert group["members"][0]["schedule"]["kind"] == "sunset-sunrise"
    assert json.loads(path.read_text())["members"][0]["entityId"] == "switch.tree"
    # From then on the group's own file wins over the old setting.
    again = holiday_lights.HolidayLights(path, None, lambda: {"sunsetSwitches": []})  # type: ignore[arg-type]
    assert [member["entityId"] for member in again.group()["members"]] == ["switch.tree"]


def test_empty_sunset_switches_migrate_to_an_empty_group(tmp_path):
    keeper = holiday_lights.HolidayLights(tmp_path / "h.json", None, lambda: {"sunsetSwitches": []})  # type: ignore[arg-type]
    assert keeper.group()["members"] == []

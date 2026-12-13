import asyncio

from app import sun_switches

ONE, TWO = sun_switches.DEFAULT_SWITCHES


def test_runs_from_sunset_to_sunrise():
    calls: list[tuple[str, str]] = []

    async def call(domain, service, data):
        calls.append((service, data["entity_id"]))

    keeper = sun_switches.SunSwitches(call)

    def look(sun, one, two, overrides=None):
        calls.clear()
        states = [{"entity_id": entity_id, "state": state} for entity_id, state in (("sun.sun", sun), (ONE, one), (TWO, two))]
        asyncio.run(keeper.tick(states, overrides or {}))
        return calls

    assert look("below_horizon", "off", "on") == [("turn_on", ONE)]
    assert look("above_horizon", "on", "unavailable") == [("turn_off", ONE)]
    assert look("above_horizon", "on", "on") == [("turn_off", TWO)]  # owed until it is reachable
    assert look("above_horizon", "on", "off") == []  # switched on by hand in daylight
    assert look("below_horizon", "off", "off", {"sunsetSwitches": []}) == []

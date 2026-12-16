"""The old "sunset switches" setting, kept only so holiday_lights.py can migrate it.

Before 2.0 a list of switches (`sunsetSwitches`, by default the lawn's two-outlet plug) ran from
sunset to sunrise. The Holiday lights group (holiday_lights.py) replaced it: on its first start it
turns that list into members on a "sunset to sunrise" schedule, and from then on keeps its own file.
"""

from __future__ import annotations

from typing import Any

DEFAULT_SWITCHES = ("switch.smart_outdoor_plug_switch_1", "switch.smart_outdoor_plug_switch_2")


def switches_from_overrides(overrides: dict[str, Any]) -> list[str]:
    raw = overrides.get("sunsetSwitches")
    if not isinstance(raw, list):
        return list(DEFAULT_SWITCHES)
    return [item for item in raw if isinstance(item, str) and item.startswith("switch.")]

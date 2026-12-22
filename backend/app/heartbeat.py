"""When each background loop last ran, for the System page.

A loop calls `beat("name")` once per pass. Kept in memory only: after a restart a loop that has
not run yet simply shows no time, which is the truth.
"""

from __future__ import annotations

import time

# How often each loop is expected to run, in seconds. A loop silent for three of these is late.
EXPECTED_EVERY_S: dict[str, float] = {
    "house_watch": 60,
    "hatch": 60,
    "modes": 60,
    "holiday_lights": 60,
    "notifier": 60,
    "discovery": 300,
    "ai_review": 300,
}

LABELS: dict[str, str] = {
    "house_watch": "House watch",
    "hatch": "Hatch schedule",
    "modes": "Home modes",
    "holiday_lights": "Holiday lights",
    "notifier": "Phone alerts",
    "discovery": "New-device check",
    "ai_review": "AI review",
}

_beats: dict[str, float] = {}


def beat(name: str, moment: float | None = None) -> None:
    _beats[name] = time.time() if moment is None else moment


def snapshot() -> dict[str, float]:
    return dict(_beats)


def reset() -> None:
    """For tests."""
    _beats.clear()

"""How long a load really takes, learned from the machine's own history.

A timed programme keeps its word, but an automatic one starts from the same figure every time and
then holds at "16 min left" until the clothes are dry. So past loads are grouped by what the machine
said at the start, and the time left is the usual length of such loads that ran at least this long.
Near the end the machine's own figure is right, and is used.
"""

from __future__ import annotations

import statistics
from typing import Any

SETTLED_S = 90.0      # the opening estimate jumps about for the first few seconds
SAME_SETTING_MIN = 2
MIN_RUNS = 3
MACHINE_KNOWS_MIN = 12  # it holds at 16 while the load is damp; at 12 it is nearly dry and right
SHORTEST_MIN = 10     # shorter is a tumble or a false start, not a load
KEEP_RUNS = 60

Points = list[tuple[float, str]]


def runs(status: Points, ends: list[tuple[float, float]], busy: set[str], done: set[str], skip: set[str]) -> list[dict[str, Any]]:
    """Finished loads as `{start, said, took}` in minutes. `ends` is when the machine said it would finish, over time."""
    found: list[dict[str, Any]] = []
    start: float | None = None
    for at, raw in status:
        state = raw.lower()
        if state in done:
            if start is not None and (at - start) / 60 >= SHORTEST_MIN:
                said = opening(start, ends)
                if said is not None:
                    found.append({"start": round(start), "said": said, "took": round((at - start) / 60)})
            start = None
        elif state in busy and state not in skip:
            start = at if start is None else start
        elif state not in busy and state not in ("unavailable", "unknown"):
            start = None
    return found


def opening(start: float, ends: list[tuple[float, float]]) -> int | None:
    """What the machine said the load would take, once its first estimate settled."""
    early = [end for at, end in ends if start - 30 <= at <= start + SETTLED_S]
    return round((early[-1] - start) / 60) if early else None


def merge(known: list[dict[str, Any]], fresh: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Both lists by start time. The recorder forgets after some days; this does not."""
    kept = {item["start"]: item for item in known}
    for item in fresh:
        if not any(abs(start - item["start"]) < 120 for start in kept):
            kept[item["start"]] = item
    return [kept[start] for start in sorted(kept)][-KEEP_RUNS:]


def left(past: list[dict[str, Any]], said: int | None, elapsed: float, machine: int | None, closing: bool) -> tuple[int | None, bool]:
    """Minutes left, and whether that figure can be trusted."""
    if machine is not None and (closing or machine <= MACHINE_KNOWS_MIN):
        return machine, True
    if said is None:
        return machine, False
    alike = [item["took"] for item in past if abs(item["said"] - said) <= SAME_SETTING_MIN]
    longer = [took for took in alike if took > elapsed]
    if len(alike) < MIN_RUNS or not longer:
        return machine, False
    return max(round(statistics.median(longer) - elapsed), 1), True

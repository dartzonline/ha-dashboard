"""How much of each Gemini model's allowance is left, and which model to ask next.

Google's free tier allows a few requests a minute and a couple of dozen a day, counted separately
for each model and reset at midnight Pacific. Every request sent is counted here, busy answers
included, because Google does not say whether those are free. Google's own word overrides the
count: a model it calls spent is left alone until the reset, whatever the count says.
"""

from __future__ import annotations

import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
PER_MINUTE = 5
MINUTE_S = 60.0


class Quota:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._day = ""
        self._used: dict[str, int] = {}
        self._spent: set[str] = set()
        self._recent: dict[str, list[float]] = defaultdict(list)
        self._rest_until: dict[str, float] = {}

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self._clock(), PACIFIC)

    def _roll(self) -> None:
        today = self._now().date().isoformat()
        if today != self._day:
            self._day, self._used, self._spent = today, {}, set()

    def resets_at(self) -> datetime:
        return (self._now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    # --- keeping ------------------------------------------------------------------------------

    def load(self, raw: Any) -> None:
        if isinstance(raw, dict) and isinstance(raw.get("used"), dict):
            self._day = str(raw.get("day", ""))
            self._used = {str(model): int(count) for model, count in raw["used"].items() if isinstance(count, int)}
            self._spent = {str(model) for model in raw.get("spent") or []}

    def dump(self) -> dict[str, Any]:
        self._roll()
        return {"day": self._day, "used": self._used, "spent": sorted(self._spent)}

    # --- what happened ------------------------------------------------------------------------

    def sent(self, model: str) -> None:
        self._roll()
        self._used[model] = self._used.get(model, 0) + 1
        self._recent[model].append(self._clock())

    def spent(self, model: str) -> None:
        """Google says this model's day is used up."""
        self._roll()
        self._spent.add(model)

    def rest(self, model: str, seconds: float = MINUTE_S) -> None:
        self._rest_until[model] = self._clock() + seconds

    # --- what is left -------------------------------------------------------------------------

    def left(self, model: str, daily: int) -> int:
        self._roll()
        return 0 if model in self._spent else max(0, daily - self._used.get(model, 0))

    def wait(self, model: str) -> float:
        """Seconds until this model may be asked again within its minute."""
        now = self._clock()
        self._recent[model] = recent = [moment for moment in self._recent[model] if now - moment < MINUTE_S]
        full = MINUTE_S - (now - recent[-PER_MINUTE]) if len(recent) >= PER_MINUTE else 0.0
        return max(0.0, full, self._rest_until.get(model, 0.0) - now)

    def pick(self, models: Iterable[str], daily: int) -> tuple[str, float] | None:
        """The model to ask and how long to wait first: the earliest listed that is ready, else the
        one ready soonest. None when every model's day is used up."""
        open_models = [(model, self.wait(model)) for model in models if self.left(model, daily)]
        return next((choice for choice in open_models if not choice[1]), min(open_models, key=lambda choice: choice[1], default=None))

    def report(self, models: Iterable[str], daily: int) -> dict[str, Any]:
        rows = []
        for model in models:
            left = self.left(model, daily)
            rows.append({"model": model, "used": daily - left, "limit": daily, "left": left})
        return {"models": rows, "left": sum(row["left"] for row in rows), "resetsAt": self.resets_at().isoformat()}

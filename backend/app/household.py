"""The API behind silent devices, the bedtime and leaving cards, storm prep, laundry, suggested rules, comfort and wear."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Awaitable, Callable

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException

from . import bedtime, comfort, laundry, leaving, morning_run, panel_lock, silence, slow_cache, storm, suggestions, wear, weather_advice
from . import rules as house_rules

logger = logging.getLogger(__name__)
SUGGEST_TTL_S = 30 * 60.0
WEAR_TTL_S = 60 * 60.0
STATS_TTL_S = 60 * 60.0
LAUNDRY_TTL_S = 60 * 60.0
LAUNDRY_HISTORY_H = 10 * 24
SETTLE_S = 4.0


@dataclass
class Sources:
    get_states: Callable[[], Awaitable[list[dict[str, Any]]]]
    get_origins: Callable[[], Awaitable[dict[str, str]]]
    get_history: Callable[[list[str], int], Awaitable[dict[str, list[tuple[float, str]]]]]
    get_statistics: Callable[[list[str], int], Awaitable[dict[str, list[dict[str, Any]]]]]
    get_zone: Callable[[], Awaitable[Any]]
    get_imperial: Callable[[], Awaitable[bool]]
    get_bins: Callable[[], Awaitable[dict[str, Any]]]
    get_night_start: Callable[[], Any]
    get_departure: Callable[[], Awaitable[Any]]
    get_forecast: Callable[[list[dict[str, Any]]], Awaitable[Any]]
    get_rooms: Callable[[], Awaitable[dict[str, Any]]]
    get_dropouts: Callable[[], Awaitable[Any]]
    get_fridge: Callable[[], Awaitable[Any]]
    get_garage: Callable[[list[dict[str, Any]]], Awaitable[Any]]
    run_calls: Callable[[dict[tuple[str, str], list[str]]], Awaitable[list[dict[str, str]]]]


class Household:
    def __init__(
        self, sources: Sources, watch: silence.SilenceWatch, engine: house_rules.RuleEngine,
        dismissed: suggestions.Dismissed, changes: comfort.ChangeLog, machines: laundry.Laundry, prep: storm.PrepLog,
    ) -> None:
        self.machines, self.prep = machines, prep
        self.sources, self.watch, self.engine, self.dismissed, self.changes = sources, watch, engine, dismissed, changes

    async def _silent(self, states: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return self.watch.look(states, await self.sources.get_origins(), time.time())

    async def silent(self) -> dict[str, Any]:
        return {"items": await self._silent(await self.sources.get_states())}

    async def evening(self) -> dict[str, Any]:
        states, bins, zone = await asyncio.gather(self.sources.get_states(), self.sources.get_bins(), self.sources.get_zone())
        silent = await self._silent(states)
        rows = bedtime.check(states, silent, bins)
        return {"show": bedtime.showing(datetime.now(zone), self.sources.get_night_start()), "rows": rows, "canFix": bool(bedtime.targets(states, silent))}

    async def close_up(self) -> dict[str, Any]:
        states = await self.sources.get_states()
        calls = bedtime.targets(states, await self._silent(states))
        failures = await self.sources.run_calls(calls)
        if calls:
            await asyncio.sleep(SETTLE_S)
        return {"sent": sum(len(ids) for ids in calls.values()), "failures": failures, **await self.evening()}

    async def morning(self) -> dict[str, Any]:
        states, bins, zone, plan, imperial = await asyncio.gather(
            self.sources.get_states(), self.sources.get_bins(), self.sources.get_zone(), self.sources.get_departure(), self.sources.get_imperial())
        local = datetime.now(zone)
        usual = (((plan or {}).get("typical") or {}).get("weekday") or {})
        inside = {str(entity["entity_id"]) for entity in states if silence.is_inside(entity)}
        left = [item for item in morning_run.left_behind(states)[0] if item["entityId"] not in inside]
        rows = leaving.rows(
            leaving.weather_row(await self.sources.get_forecast(states), local, imperial), leaving.car_row(plan), bins, left, await self._silent(states))
        return {"show": leaving.showing(local, usual.get("minute")), "usual": usual.get("time"), "rows": rows}

    async def storm(self) -> dict[str, Any]:
        states, bins, plan, imperial = await asyncio.gather(
            self.sources.get_states(), self.sources.get_bins(), self.sources.get_departure(), self.sources.get_imperial())
        forecast = await self.sources.get_forecast(states)
        advice = [item.as_dict() for item in weather_advice.build_advice(forecast, imperial)] if forecast else []
        weather = storm.threats(advice)
        return {"show": bool(weather), "weather": weather, "rows": storm.checklist(weather, states, await self._silent(states), bins, plan, self.prep.ticked())}

    async def laundry(self) -> dict[str, Any]:
        states = await self.sources.get_states()
        pairs = self.machines.history_ids(states)

        async def load() -> bool:
            history = await self.sources.get_history([*pairs, *pairs.values()], LAUNDRY_HISTORY_H)
            for status, ends in pairs.items():
                self.machines.learn(status, history.get(status) or [], history.get(ends) or [])
            return True

        if pairs:
            try:
                await slow_cache.cached("laundry-runs", LAUNDRY_TTL_S, load)
            except (ConnectionError, RuntimeError, asyncio.TimeoutError, httpx.HTTPError):
                logger.warning("Laundry: no history to learn from", exc_info=True)
        return {"machines": self.machines.status(states, time.time())}

    async def suggested(self) -> list[dict[str, Any]]:
        states, zone = await asyncio.gather(self.sources.get_states(), self.sources.get_zone())
        ids = suggestions.watched(states)

        async def load() -> dict[str, list[tuple[float, str]]]:
            return await self.sources.get_history(ids, 8 * 24)

        history = await slow_cache.cached("suggestions", SUGGEST_TTL_S, load)
        return suggestions.find(history, states, self.engine.rules, self.dismissed.load(), zone, time.time())

    async def rooms(self) -> dict[str, Any]:
        balance, zone = await asyncio.gather(self.sources.get_rooms(), self.sources.get_zone())
        ids = [room["entityId"] for room in balance.get("rooms", [])]
        if reference := (balance.get("reference") or {}).get("entityId"):
            ids.append(reference)

        async def load() -> dict[str, list[dict[str, Any]]]:
            return await self.sources.get_statistics(ids, comfort.DAYS + 1)

        stats: dict[str, list[dict[str, Any]]] = {}
        if ids:
            try:
                stats = await slow_cache.cached(f"comfort:{','.join(ids)}", STATS_TTL_S, load)
            except (ConnectionError, RuntimeError, asyncio.TimeoutError, httpx.HTTPError):
                logger.warning("Comfort: no daily statistics", exc_info=True)
        return comfort.report(balance, stats, self.changes.load(), zone, datetime.now(zone).date())

    async def wearing(self) -> list[dict[str, Any]]:
        async def load() -> list[dict[str, Any]]:
            states, zone = await asyncio.gather(self.sources.get_states(), self.sources.get_zone())
            ids = [str(entity["entity_id"]) for entity in wear.battery_sensors(states)]

            async def batteries() -> dict[str, list[dict[str, Any]]]:
                found: dict[str, list[dict[str, Any]]] = {}
                for start in range(0, len(ids), 50):
                    found.update(await self.sources.get_statistics(ids[start:start + 50], wear.HISTORY_DAYS))
                return found

            stats, dropouts, fridge, garage = await asyncio.gather(
                batteries(), self.sources.get_dropouts(), self.sources.get_fridge(), self.sources.get_garage(states))
            return wear.items(states, stats, (dropouts or {}).get("devices", []), fridge, garage, zone, datetime.now(zone).date())

        return await slow_cache.cached("wear", WEAR_TTL_S, load)


def build_router(house: Household, require: list[Any]) -> APIRouter:
    router = APIRouter(dependencies=require)
    settings_pin, routine_pin = [Depends(panel_lock.require_unlock("settings"))], [Depends(panel_lock.require_unlock("routines"))]

    async def reading(work: Awaitable[Any]) -> Any:
        try:
            return await work
        except (httpx.HTTPError, ConnectionError, RuntimeError, asyncio.TimeoutError) as error:
            raise HTTPException(502, "Couldn't read the house from Home Assistant.") from error

    @router.get("/api/silent")
    async def silent() -> dict[str, Any]:
        """Locks, doors and sensors whose shown state is old because the device stopped reporting."""
        return await reading(house.silent())

    @router.get("/api/bedtime")
    async def evening() -> dict[str, Any]:
        return await reading(house.evening())

    @router.post("/api/actions/bedtime", dependencies=routine_pin)
    async def close_up(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        """Locks the doors, closes the garage and turns off what was left on, then checks again."""
        if payload.get("confirm") is not True:
            raise HTTPException(400, "Closing up requires explicit confirmation")
        return await reading(house.close_up())

    @router.get("/api/leaving")
    async def morning() -> dict[str, Any]:
        return await reading(house.morning())

    @router.get("/api/storm")
    async def weather_prep() -> dict[str, Any]:
        """What to do before the wind, freeze or storm in the forecast; empty in ordinary weather."""
        return await reading(house.storm())

    @router.post("/api/storm/{row_id}")
    async def ticked(row_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        if row_id not in storm.BY_HAND or not isinstance(payload.get("done"), bool):
            raise HTTPException(422, "Not something on the list")
        house.prep.tick(row_id, payload["done"])
        return await reading(house.storm())

    @router.get("/api/laundry")
    async def machines() -> dict[str, Any]:
        return await reading(house.laundry())

    @router.post("/api/laundry/{entity_id}/emptied")
    async def emptied(entity_id: str) -> dict[str, Any]:
        """Someone moved the load: the panel stops mentioning it. Nothing is sent to the machine."""
        if not house.machines.emptied(entity_id):
            raise HTTPException(404, "That machine has nothing waiting.")
        return await reading(house.laundry())

    @router.get("/api/rule-suggestions")
    async def suggested() -> dict[str, Any]:
        return {"suggestions": await reading(house.suggested())}

    @router.post("/api/rule-suggestions/{suggestion_id}/accept", dependencies=settings_pin)
    async def accept(suggestion_id: str) -> dict[str, Any]:
        """Adds the rule as the panel worked it out, never as the browser describes it."""
        match = next((item for item in await reading(house.suggested()) if item["id"] == suggestion_id), None)
        if match is None:
            raise HTTPException(404, "That suggestion is no longer there.")
        try:
            rule = house.engine.add(house_rules.validate_rule(match["rule"]))
        except house_rules.RuleError as error:
            raise HTTPException(422, str(error)) from error
        return {"rule": rule, "suggestions": await reading(house.suggested())}

    @router.post("/api/rule-suggestions/{suggestion_id}/dismiss", dependencies=settings_pin)
    async def dismiss(suggestion_id: str) -> dict[str, Any]:
        if len(suggestion_id) > 255:
            raise HTTPException(422, "Not a suggestion")
        house.dismissed.add(suggestion_id)
        return {"suggestions": await reading(house.suggested())}

    @router.get("/api/comfort")
    async def rooms() -> dict[str, Any]:
        return await reading(house.rooms())

    @router.post("/api/comfort/changes")
    async def changed(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        entity_id, action = payload.get("entityId"), payload.get("action")
        report = await reading(house.rooms())
        if action not in comfort.ACTIONS or not any(room["entityId"] == entity_id for room in report["rooms"]):
            raise HTTPException(422, "Pick a room and what you changed")
        house.changes.add(str(entity_id), str(action), datetime.now(await house.sources.get_zone()).date())
        return await reading(house.rooms())

    @router.delete("/api/comfort/changes/{change_id}")
    async def undo_change(change_id: str) -> dict[str, Any]:
        if not house.changes.remove(change_id):
            raise HTTPException(404, "That change isn't in the list.")
        return await reading(house.rooms())

    @router.get("/api/wear")
    async def wearing() -> dict[str, Any]:
        return {"items": await reading(house.wearing())}

    return router

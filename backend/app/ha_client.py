import asyncio
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from .config import Settings


class HomeAssistantClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = httpx.AsyncClient(
            base_url=self.settings.ha_url,
            headers={"Authorization": f"Bearer {self.settings.ha_token}"},
            timeout=15,
            trust_env=False,
            # A wall dashboard fires many concurrent HA calls (states poll, several tiles'
            # history fetches, service calls) -- a 1-connection pool serialized all of them
            # through a single socket. Home Assistant's own HTTP API handles concurrent
            # requests fine, so this was pure self-inflicted queueing.
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def health(self) -> bool:
        if not self.settings.configured:
            return False
        try:
            response = await self.client.get("/api/states/__healthcheck__.probe")
            return response.status_code in {200, 404}
        except httpx.HTTPError:
            return False

    # Twenty-odd features read every state (about a thousand entities, ~0.5 MB from Home Assistant).
    # When the panel opens, several of those run at once; they now share one fetch, and a snapshot
    # under STATES_TTL_S old is reused. A service call drops the snapshot, so a read right after a
    # tap sees the change. Callers get their own list but share the entity dicts: never mutate them.
    STATES_TTL_S = 2.0

    async def states(self) -> list[dict[str, Any]]:
        cached = getattr(self, "_states_cache", None)
        if cached is not None and time.monotonic() - cached[0] < self.STATES_TTL_S:
            return list(cached[1])
        pending: asyncio.Future[list[dict[str, Any]]] | None = getattr(self, "_states_pending", None)
        if pending is None or pending.done():
            pending = asyncio.ensure_future(self._fetch_states())
            self._states_pending = pending
        return list(await asyncio.shield(pending))

    async def _fetch_states(self) -> list[dict[str, Any]]:
        generation = getattr(self, "_states_generation", 0)
        response = await self.client.get("/api/states")
        response.raise_for_status()
        states = response.json()
        if generation == getattr(self, "_states_generation", 0):
            self._states_cache = (time.monotonic(), states)
        return states

    def forget_states(self) -> None:
        """Drop the shared snapshot (after anything that changes the house)."""
        self._states_cache = None
        self._states_generation = getattr(self, "_states_generation", 0) + 1

    async def state(self, entity_id: str) -> dict[str, Any]:
        response = await self.client.get(f"/api/states/{entity_id}")
        response.raise_for_status()
        return response.json()

    async def call_service(
        self, domain: str, service: str, data: dict[str, Any]
    ) -> list[dict[str, Any]]:
        try:
            response = await self.client.post(f"/api/services/{domain}/{service}", json=data)
        finally:
            self.forget_states()
        response.raise_for_status()
        return response.json()

    async def config(self) -> dict[str, Any]:
        """Home Assistant's core config: location, units, and the time zone the house lives in."""
        response = await self.client.get("/api/config")
        response.raise_for_status()
        return response.json()

    async def services(self) -> list[dict[str, Any]]:
        response = await self.client.get("/api/services")
        response.raise_for_status()
        return response.json()

    async def raw_get(self, path: str) -> httpx.Response:
        """Fetch an arbitrary Home-Assistant-relative path (e.g. an entity_picture) with auth attached."""
        return await self.client.get(path)

    async def history(self, entity_id: str, hours: int = 24) -> list[list[dict[str, Any]]]:
        return await self.history_many([entity_id], hours)

    async def history_with_attributes(self, entity_id: str, hours: int = 24) -> list[list[dict[str, Any]]]:
        """One entity's history *with* attributes, for state that lives in an attribute (a
        thermostat's `hvac_action`). Kept to a single entity: attributes make every row large."""
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=hours)
        response = await self.client.get(
            f"/api/history/period/{start.isoformat()}",
            params={"filter_entity_id": entity_id, "end_time": end.isoformat()},
        )
        response.raise_for_status()
        return response.json()

    async def history_many(self, entity_ids: list[str], hours: int = 24) -> list[list[dict[str, Any]]]:
        """History for several entities in one round trip.

        Home Assistant's history endpoint accepts a comma-separated `filter_entity_id` and returns
        one series per entity, which is the difference between one request and ninety-eight when
        summarising every device_tracker on the network.
        """
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=hours)
        # Home Assistant treats both flags as present-or-absent -- `no_attributes=false` still
        # switched attributes *off*, so this was always attribute-free in practice. Every consumer
        # (sparklines, timelines, the network/health insights) reads only `state` and
        # `last_changed`/`last_updated`, and a 30-day series with attributes on every row is many
        # times the size, so asking for them would be pure bandwidth. `minimal_response` on top
        # trims the intermediate rows further (no entity_id/last_updated on unchanged rows).
        response = await self.client.get(
            f"/api/history/period/{start.isoformat()}",
            params={
                "filter_entity_id": ",".join(entity_ids),
                # Without an end, Home Assistant returns only the first day after `start`: a 30-day
                # request came back as one day from a month ago (empty once that is past retention).
                "end_time": end.isoformat(),
                "minimal_response": "true",
                "no_attributes": "true",
            },
        )
        response.raise_for_status()
        return response.json()

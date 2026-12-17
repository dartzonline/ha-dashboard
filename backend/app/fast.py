"""Speed helpers: lean state payloads, fast JSON, and precompressed static files.

The panel's two heaviest transfers are the full `/api/states` snapshot (about a thousand entities,
~0.5 MB as Home Assistant sends it) and the stream of `state_changed` events. Both carry fields no
screen reads: each state's `context` and `last_reported`, and each event's full `old_state` (the
panel only needs the old state's value). `slim_state` / `slim_event` drop those, and `json_response`
encodes with orjson instead of FastAPI's generic encoder, which walks every value in Python.

`PrecompressedStaticFiles` serves `name.br` / `name.gz` written next to each built file (see
frontend/scripts/compress.mjs) when the browser accepts them, so the tablet downloads about a fifth
of the bytes with no compression work on the add-on (gzip only through ingress, see below). Vite's hashed files under `assets/` never
change, so they are cached for a year; `index.html` is revalidated on every load so a new version
is picked up straight away.
"""

from __future__ import annotations

import os
from mimetypes import guess_type
from typing import Any

import orjson
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

_DROP = ("context", "last_reported")
IMMUTABLE = "public, max-age=31536000, immutable"
REVALIDATE = "no-cache"


def slim_state(entity: Any) -> Any:
    """A state without the fields the panel never reads. Returns a new dict; the input is untouched."""
    if not isinstance(entity, dict) or not any(key in entity for key in _DROP):
        return entity
    return {key: value for key, value in entity.items() if key not in _DROP}


def slim_states(states: list[Any]) -> list[Any]:
    return [slim_state(entity) for entity in states]


def slim_event(message: Any) -> Any:
    """A bridge message for the browser: `state_changed` events keep only what the panel uses."""
    if not isinstance(message, dict) or message.get("type") != "event":
        return message
    event = message.get("event")
    data = event.get("data") if isinstance(event, dict) else None
    if not isinstance(data, dict):
        return message
    old = data.get("old_state")
    slim_data: dict[str, Any] = {
        "entity_id": data.get("entity_id"),
        "new_state": slim_state(data.get("new_state")),
        "old_state": {"state": old.get("state")} if isinstance(old, dict) else None,
    }
    return {
        "type": "event",
        "event": {"event_type": event.get("event_type"), "time_fired": event.get("time_fired"), "data": slim_data},
    }


def dumps(value: Any) -> bytes:
    return orjson.dumps(value, option=orjson.OPT_NON_STR_KEYS)


def json_response(value: Any, status_code: int = 200, headers: dict[str, str] | None = None) -> Response:
    return Response(dumps(value), status_code=status_code, headers=headers, media_type="application/json")


class PrecompressedStaticFiles(StaticFiles):
    """StaticFiles that prefers a `.br` or `.gz` twin of the file, and sets cache headers."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        headers = Headers(scope=scope)
        accepted = headers.get("accept-encoding", "")
        # Through Home Assistant ingress the Supervisor's proxy decodes the body itself and drops
        # Content-Encoding; it always understands gzip but may not have brotli, so offer gzip only.
        choices = (("gzip", ".gz"),) if "x-ingress-path" in headers else (("br", ".br"), ("gzip", ".gz"))
        for encoding, suffix in choices:
            if encoding not in accepted:
                continue
            full, stat = self.lookup_path(path + suffix)
            if not full or stat is None:
                continue
            original, original_stat = self.lookup_path(path)
            if not original or original_stat is None:
                continue
            response = self.file_response(full, stat, scope)
            if response.status_code == 304:
                return self._cache(path, response)
            # The twin's type would be "application/gzip"; the browser needs the original's.
            content_type = guess_type(original)[0] or "application/octet-stream"
            if content_type.startswith("text/"):
                content_type += "; charset=utf-8"
            response.headers["content-type"] = content_type
            response.headers["content-encoding"] = encoding
            response.headers["vary"] = "Accept-Encoding"
            return self._cache(path, response)
        response = await super().get_response(path, scope)
        return self._cache(path, response)

    @staticmethod
    def _cache(path: str, response: Response) -> Response:
        if response.status_code in (200, 304):
            hashed = path.replace(os.sep, "/").startswith("assets/")
            response.headers["cache-control"] = IMMUTABLE if hashed else REVALIDATE
        return response

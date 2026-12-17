import asyncio
import gzip
import json

import httpx
from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.testclient import TestClient

from app import fast
from app.config import Settings
from app.ha_client import HomeAssistantClient

ENTITY = {
    "entity_id": "light.porch", "state": "on", "attributes": {"friendly_name": "Porch"},
    "last_changed": "2026-12-16T10:00:00+00:00", "last_updated": "2026-12-16T10:00:00+00:00",
    "last_reported": "2026-12-16T10:00:00+00:00", "context": {"id": "x" * 26, "parent_id": None, "user_id": None},
}


def test_slim_state_drops_unused_fields_and_leaves_the_input_alone():
    slim = fast.slim_state(ENTITY)
    assert "context" not in slim and "last_reported" not in slim
    assert slim["last_updated"] == ENTITY["last_updated"] and slim["attributes"] == ENTITY["attributes"]
    assert "context" in ENTITY


def test_slim_event_keeps_what_the_panel_reads():
    message = {"type": "event", "event": {"event_type": "state_changed", "time_fired": "t", "context": {"id": "c"}, "data": {
        "entity_id": "light.porch", "new_state": ENTITY, "old_state": {**ENTITY, "state": "off"},
    }}}
    slim = fast.slim_event(message)
    data = slim["event"]["data"]
    assert data["entity_id"] == "light.porch"
    assert data["new_state"]["state"] == "on" and "context" not in data["new_state"]
    assert data["old_state"] == {"state": "off"}
    assert len(fast.dumps(slim)) < len(json.dumps(message)) / 2
    # Other bridge messages pass through.
    assert fast.slim_event({"type": "resync"}) == {"type": "resync"}
    removed = fast.slim_event({"type": "event", "event": {"data": {"entity_id": "light.gone", "new_state": None, "old_state": ENTITY}}})
    assert removed["event"]["data"]["new_state"] is None


def test_precompressed_static_files(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    body = b"console.log('hello');" * 200
    (assets / "app-abc123.js").write_bytes(body)
    (assets / "app-abc123.js.gz").write_bytes(gzip.compress(body))
    (tmp_path / "index.html").write_text("<!doctype html><title>x</title>")
    app = FastAPI()
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.mount("/", fast.PrecompressedStaticFiles(directory=tmp_path, html=True))
    client = TestClient(app)

    response = client.get("/assets/app-abc123.js", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == fast.IMMUTABLE
    assert response.content == body  # httpx decodes it
    assert int(response.headers["content-length"]) < len(body) / 5

    (assets / "app-abc123.js.br").write_bytes(b"not really brotli")
    direct = client.get("/assets/app-abc123.js", headers={"Accept-Encoding": "gzip, br"}, follow_redirects=False)
    assert direct.headers["content-encoding"] == "br"
    ingress = client.get("/assets/app-abc123.js", headers={"Accept-Encoding": "gzip, br", "X-Ingress-Path": "/api/hassio_ingress/abc"})
    assert ingress.headers["content-encoding"] == "gzip" and ingress.content == body

    plain = client.get("/assets/app-abc123.js", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.content == body

    index = client.get("/")
    assert index.status_code == 200 and index.headers["cache-control"] == fast.REVALIDATE


class CountingTransport(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.gets = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/api/states":
            self.gets += 1
            await asyncio.sleep(0.01)
            return httpx.Response(200, json=[ENTITY])
        return httpx.Response(200, json=[])


def test_concurrent_state_reads_share_one_fetch_and_a_service_call_refreshes():
    async def run():
        client = HomeAssistantClient(Settings(ha_url="http://ha", ha_token="t", cors_origins=()))
        transport = CountingTransport()
        client.client = httpx.AsyncClient(base_url="http://ha", transport=transport)
        results = await asyncio.gather(*(client.states() for _ in range(8)))
        assert transport.gets == 1 and all(result == [ENTITY] for result in results)
        assert results[0] is not results[1]  # each caller gets its own list
        await client.states()
        assert transport.gets == 1  # still fresh
        await client.call_service("light", "turn_off", {"entity_id": "light.porch"})
        await client.states()
        assert transport.gets == 2
        await client.close()

    asyncio.run(run())

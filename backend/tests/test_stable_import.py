import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app import dashboard_config, panel_lock, stable_import
from app.main import app

STABLE_CONFIG = {
    "sections": None,
    "nightModeIndoorLights": ["light.kitchen", "light.hall"],
    "energyRatePerKwh": 0.15,
    "wholeHomeEnergyEntity": None,
    "energyFixedMonthly": 5000,  # over the limit here
    "ignoredEntityIds": [],
    "lightAutoOffMinutes": 240,
    "lightAutoOffExcludedIds": ["light.master_bedroom_hatch_clock_display"],
    "quickLinks": [{"label": "Plex", "url": "http://192.168.1.53:32400/web"}],
    "guestWifi": {"ssid": "guests", "security": "WPA", "hidden": False, "hasPassword": True},
    "sunsetSwitches": ["switch.lawn"],
}


def stable(handler_log):
    def handler(request: httpx.Request) -> httpx.Response:
        handler_log.append((request.method, request.url.path))
        if request.url.path == "/api/config":
            return httpx.Response(200, json=STABLE_CONFIG)
        if request.url.path == "/api/wifi":
            return httpx.Response(200, json={"configured": True, "ssid": "guests", "password": "s3cret-pass", "security": "WPA", "hidden": False})
        return httpx.Response(404)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_reads_settings_and_wifi_skips_bad_and_never_writes():
    log = []
    chosen, skipped, base = asyncio.run(stable_import.read_stable("http://127.0.0.1:8000/ignored/path", stable(log)))
    assert base == "http://127.0.0.1:8000"
    assert {method for method, _ in log} == {"GET"}
    assert chosen["quickLinks"][0]["label"] == "Plex"
    assert chosen["lightAutoOffExcludedIds"] == ["light.master_bedroom_hatch_clock_display"]
    assert chosen["guestWifi"] == {"ssid": "guests", "password": "s3cret-pass", "security": "WPA", "hidden": False}
    assert "sections" not in chosen and "wholeHomeEnergyEntity" not in chosen  # nothing of the household's
    assert "sunsetSwitches" not in chosen  # Holiday lights own those here
    assert "energyFixedMonthly" in skipped and "energyFixedMonthly" not in chosen  # one bad setting doesn't stop the rest
    assert chosen["energyRatePerKwh"] == 0.15


@pytest.mark.parametrize("source", ["http://8.8.8.8:8000", "ftp://192.168.1.87", "not a url"])
def test_only_a_lan_address_is_accepted(source):
    with pytest.raises(stable_import.ImportRefused):
        asyncio.run(stable_import.read_stable(source, stable([])))


def test_endpoint_saves_and_needs_the_pin(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard_config, "_storage_path", lambda: tmp_path / "dashboard-config.json")
    keeper = panel_lock.PanelLock(tmp_path / "panel-lock.json")
    monkeypatch.setattr(panel_lock, "keeper", keeper)

    async def fake_read(source):
        return {"quickLinks": [{"label": "Hubitat", "url": "http://192.168.1.60"}]}, {"binSchedule": "bad"}, "http://192.168.1.87:8000"

    monkeypatch.setattr(stable_import, "read_stable", fake_read)
    client = TestClient(app)
    body = client.post("/api/import/stable", json={"source": "http://192.168.1.87:8000"}).json()
    assert body["imported"] == ["Quick links"] and body["skipped"][0]["setting"] == "Bin night"
    assert client.get("/api/links").json()["links"][0]["label"] == "Hubitat"

    keeper.set_pin("2468", None)
    assert client.post("/api/import/stable", json={"source": "http://192.168.1.87:8000"}).status_code == 401

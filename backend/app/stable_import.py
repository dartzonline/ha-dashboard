"""Copy the household's settings from the stable Home Panel into this one.

The preview add-on keeps its own data folder, so it starts without the settings made on the stable
panel: guest Wi-Fi, quick links, the lights auto-off must never touch, bin night, notification
phones and so on. This reads them over the stable panel's own read-only API (`GET /api/config` and,
for the Wi-Fi password, `GET /api/wifi`) and saves them here. It never writes to the stable panel.

Only a LAN address is accepted as the source (private, loopback or link-local), so this cannot be
turned into a way to make the add-on fetch from the internet. Each setting is checked on its own:
one the stable version stores differently is skipped and named, and the rest still copy.

Left alone on purpose: `sunsetSwitches` (this version runs them as Holiday lights) and `homeModes`
(the stable panel has none).
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from .dashboard_config import DashboardConfigPayload

IMPORT_KEYS = (
    "sections",
    "nightModeIndoorLights",
    "energyRatePerKwh",
    "energyFixedMonthly",
    "wholeHomeEnergyEntity",
    "ignoredEntityIds",
    "lightAutoOffMinutes",
    "lightAutoOffExcludedIds",
    "binSchedule",
    "morningRun",
    "hatchSchedule",
    "notifications",
    "quickLinks",
)

LABELS = {
    "sections": "Dashboard tiles",
    "nightModeIndoorLights": "Night Mode lights",
    "energyRatePerKwh": "Energy rate",
    "energyFixedMonthly": "Monthly fixed charge",
    "wholeHomeEnergyEntity": "Whole-home energy meter",
    "ignoredEntityIds": "Declined devices",
    "lightAutoOffMinutes": "Light auto-off time",
    "lightAutoOffExcludedIds": "Lights auto-off never touches",
    "binSchedule": "Bin night",
    "morningRun": "Morning run",
    "hatchSchedule": "Hatch schedule",
    "notifications": "Phone alerts",
    "quickLinks": "Quick links",
    "guestWifi": "Guest Wi-Fi",
}

TIMEOUT_S = 10.0


class ImportRefused(ValueError):
    """The source address is not acceptable, or the stable panel could not be read."""


async def _lan_only(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ImportRefused("Use an address like http://192.168.1.87:8000")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(parts.hostname, parts.port or 80, type=socket.SOCK_STREAM)
    except OSError as error:
        raise ImportRefused(f"Couldn't find {parts.hostname} on the network") from error
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not (address.is_private or address.is_loopback or address.is_link_local):
            raise ImportRefused("The stable panel must be on your home network")
    return f"{parts.scheme}://{parts.netloc}"


def _usable(key: str, value: Any) -> bool:
    if value is None:
        return False
    if key == "sections":  # None means "the built-in layout"; nothing of the household's to copy
        return isinstance(value, list) and bool(value)
    return True


def _check(key: str, value: Any) -> str | None:
    """None when `value` is valid for `key` here, else a short reason."""
    try:
        DashboardConfigPayload(**{key: value})
    except ValidationError as error:
        first = error.errors()[0] if error.errors() else {}
        return str(first.get("msg") or "not valid here")
    return None


async def read_stable(source: str, client: httpx.AsyncClient | None = None) -> tuple[dict[str, Any], dict[str, str], str]:
    """Returns (settings to save, skipped {key: reason}, the base address read)."""
    base = await _lan_only(source)
    own = client is None
    http = client or httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=False, trust_env=False)
    try:
        try:
            config_response = await http.get(f"{base}/api/config")
            config_response.raise_for_status()
            config = config_response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ImportRefused(f"Couldn't read the stable panel at {base}") from error
        wifi: dict[str, Any] | None = None
        try:
            wifi_response = await http.get(f"{base}/api/wifi")
            if wifi_response.status_code == 200:
                wifi = wifi_response.json()
        except (httpx.HTTPError, ValueError):
            wifi = None
    finally:
        if own:
            await http.aclose()

    if not isinstance(config, dict):
        raise ImportRefused("The stable panel answered with something unexpected")
    chosen: dict[str, Any] = {}
    skipped: dict[str, str] = {}
    for key in IMPORT_KEYS:
        value = config.get(key)
        if not _usable(key, value):
            continue
        reason = _check(key, value)
        if reason:
            skipped[key] = reason
        else:
            chosen[key] = value
    if isinstance(wifi, dict) and wifi.get("configured") and wifi.get("ssid"):
        guest = {"ssid": wifi["ssid"], "password": wifi.get("password") or "", "security": wifi.get("security") or "WPA", "hidden": bool(wifi.get("hidden"))}
        reason = _check("guestWifi", guest)
        if reason:
            skipped["guestWifi"] = reason
        else:
            chosen["guestWifi"] = guest
    return chosen, skipped, base


def summary(chosen: dict[str, Any], skipped: dict[str, str], base: str) -> dict[str, Any]:
    return {
        "source": base,
        "imported": [LABELS.get(key, key) for key in chosen],
        "skipped": [{"setting": LABELS.get(key, key), "reason": reason} for key, reason in skipped.items()],
    }

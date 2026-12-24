import asyncio
import contextlib
import logging
import math
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import urlencode

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, ORJSONResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field

from . import discovery as device_discovery
from . import modes as home_modes
from . import panel_lock
from . import heartbeat, holiday_lights, system_status
from . import rules as house_rules
from . import about, air_quality, bins, car_energy, connectivity, departure, flaky, fridge_trend, garage_health, garden, hatch, home_health, house_watch, hvac_runtime, local_time, maintenance, morning_run, notifier, room_balance, routines, salt_watch, slow_cache, weather_advice, weekly
from . import ai_facts, ai_review, den_scenes, echo_den, host_load, network_mesh, fast, habits, house_log, inbox, stable_import
from . import comfort, household, laundry, pictures, silence, storm, suggestions, wear
from .storage import data_file
from .config import load_settings
from .dashboard_config import DashboardConfigPayload, clear_overrides, load_overrides, save_overrides
from .entity_registry import RegistrySnapshot
from .event_bridge import EventBridge
from .flights import close_http_client, get_http_client
from .flights import nearby_aircraft
from .flights import router as flights_router
from .ha_client import HomeAssistantClient
from .photos import close_http_client as close_photos_http_client
from .photos import router as photos_router

logger = logging.getLogger(__name__)
settings = load_settings()
bridge = EventBridge(settings)
ha_client = HomeAssistantClient(settings)
registry_snapshot = RegistrySnapshot(bridge)
salt_log = salt_watch.SaltWatch(data_file("salt-log.json"))
hvac_log = hvac_runtime.HvacLog(data_file("hvac-log.json"))
battery_log = habits.BatteryLog(data_file("battery-log.json"))
run_tracker = morning_run.MorningRun()
holiday_keeper = holiday_lights.HolidayLights(data_file("holiday-lights.json"), ha_client.call_service, load_overrides)


async def watch_tick(states: list[dict[str, Any]], moment: float) -> None:
    """Per-minute observers riding on house watch's state read: the salt log and the morning run."""
    salt = maintenance.salt_status(states)
    if salt is not None and not salt.get("sensorFault"):
        salt_log.record(salt.get("percent"), moment)
    overrides = load_overrides()
    zone_now = await local_time.home_zone(ha_client.config)
    await holiday_keeper.tick(states, datetime.fromtimestamp(moment, zone_now))
    house_watch.set_scheduled_ids(member["entityId"] for member in holiday_keeper.group().get("members") or [])
    await mode_keeper.tick(states, datetime.fromtimestamp(moment, zone_now), moment, home_modes.settings_from_overrides(overrides))
    heartbeat.beat("modes")
    try:
        await silence_watch.tick(states, await entity_origins(), mode_keeper.state()["mode"], moment)
    except Exception:  # noqa: BLE001 - a check that fails must not stop the rules below
        logger.warning("The silent-device check failed", exc_info=True)
    try:
        await laundry_watch.tick(states, mode_keeper.state()["mode"], moment)
    except Exception:  # noqa: BLE001
        logger.warning("The laundry check failed", exc_info=True)
    await rule_engine.tick(states, datetime.fromtimestamp(moment, zone_now), moment)
    run_settings = morning_run.settings_from_overrides(overrides)
    zone = await local_time.home_zone(ha_client.config)
    run_tracker.observe(states, moment, datetime.fromtimestamp(moment, zone), run_settings)
    await run_tracker.maybe_vacuum(states, moment, run_settings, ha_client.call_service)
    await inbox.tick(house_watcher, lambda: local_time.home_zone(ha_client.config), overrides)


house_watcher = house_watch.HouseWatch(
    get_states=ha_client.states, call_service=ha_client.call_service, store_path=data_file("house-watch-journal.json"),
    on_tick=watch_tick,
)


async def run_status_now(states: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    states = states if states is not None else await ha_client.states()
    zone = await local_time.home_zone(ha_client.config)
    moment = time.time()
    return run_tracker.status(states, moment, datetime.fromtimestamp(moment, zone), morning_run.settings_from_overrides(load_overrides()))

NIGHT_MODE_INDOOR_LIGHTS_DEFAULT = {
    "light.smart_wi_fi_switch_2",
    "light.media_room_media_hue",
    "light.media_room_media_room",
    "light.my_rest_light",
    "light.my_rest_clock",
    "light.chandelier",
}
NIGHT_MODE_PROTECTED_TERMS = {
    "alarm", "appliance", "child_lock", "continuous_monitoring", "do_not_disturb",
    "driveway", "dryer", "dyson", "firmware", "garage", "outdoor", "patio",
    "porch", "refrigerator", "roborock", "safety", "toddler", "vacuum", "washer",
}


class NightModeRequest(BaseModel):
    confirm: bool = False


# Which Home Assistant services the dashboard may call. The panel is LAN-only by design and has
# no login of its own, so this list -- not authentication -- is what keeps a wall tablet (or
# anything else on the LAN) to *device* controls. `None` allows every service in the domain;
# `homeassistant` is narrowed to the three generic toggles because that domain also carries
# `restart`, `stop` and `reload_*`. shell_command, python_script, hassio, persistent_notification
# and the rest are absent on purpose: nothing on the dashboard needs them and each is a way to
# run code or change configuration.
SERVICE_ALLOWLIST: dict[str, frozenset[str] | None] = {
    "light": None,
    "switch": None,
    "lock": None,
    "cover": None,
    "climate": None,
    "fan": None,
    "media_player": None,
    "vacuum": None,
    "scene": None,
    "script": None,
    "button": None,
    "update": None,
    "number": None,
    "select": None,
    "input_boolean": None,
    "input_number": None,
    "input_select": None,
    "humidifier": None,
    "water_heater": None,
    "remote": None,
    "siren": None,
    "homeassistant": frozenset({"turn_on", "turn_off", "toggle"}),
}
_SERVICE_NAME = re.compile(r"^[a-z0-9_]+$")


def service_allowed(domain: str, service: str) -> bool:
    if not (_SERVICE_NAME.match(domain) and _SERVICE_NAME.match(service)):
        return False
    if domain not in SERVICE_ALLOWLIST:
        return False
    allowed = SERVICE_ALLOWLIST[domain]
    return allowed is None or service in allowed


def addon_version(config_path: Path | None = None) -> str:
    """The `version:` from the add-on's config.yaml, so /docs and the OpenAPI title track releases.

    Parsed with a regex rather than a YAML library because it is one line and pulling in PyYAML for
    it would be the only reason the runtime needed it. `config.yaml` sits at the repo root in
    development and is copied to the same place relative to the app in the image.
    """
    path = config_path or Path(__file__).resolve().parents[2] / "config.yaml"
    try:
        for line in path.read_text().splitlines():
            match = re.match(r"^version:\s*[\"']?([0-9A-Za-z.\-+]+)[\"']?\s*$", line)
            if match:
                return match.group(1)
    except OSError:
        pass
    return "0.0.0"


phone_notifier = notifier.Notifier(notifier.Sources(
    get_states=ha_client.states,
    call_service=ha_client.call_service,
    get_zone=lambda: local_time.home_zone(ha_client.config),
    get_overrides=load_overrides,
    get_forecast=lambda latitude, longitude: weather_advice.fetch_forecast(get_http_client(), latitude, longitude),
    get_imperial=lambda: local_time.home_is_imperial(ha_client.config),
    watcher=house_watcher,
    location=lambda states: home_location(states),
    get_run_status=lambda: run_status_now(),
    get_salt_forecast=lambda: salt_log.forecast(),
    get_routines=lambda: routine_report_now(),
))
phone_notifier.send = inbox.mirror_sends(phone_notifier.send)  # type: ignore[method-assign]


async def notify_new_device(title: str, message: str) -> None:
    inbox.post("devices", title, message, "info", key=f"new-device:{message}")
    settings_now = notifier.settings_from_overrides(load_overrides())
    if settings_now.targets:
        await phone_notifier.send(notifier.Message(key="discovery", title=title, message=message, tag="new-device"), settings_now.targets)


device_finder = device_discovery.Discovery(
    data_file("discovery.json"), get_states=ha_client.states, get_registry=registry_snapshot.get, notify=notify_new_device,
)


async def household_phones() -> tuple[str, ...]:
    """The phones chosen for notifications, or every phone with the Home Assistant app when none are."""
    chosen = notifier.settings_from_overrides(load_overrides()).targets
    if chosen:
        return chosen
    services = await ha_client.services()
    return tuple(
        f"notify.{name}"
        for domain in services if isinstance(domain, dict) and domain.get("domain") == "notify"
        for name in (domain.get("services") or {})
        if name.startswith("mobile_app_") and "dashboard" not in name
    )


async def notify_household(title: str, message: str) -> None:
    targets = await household_phones()
    if targets:
        await phone_notifier.send(notifier.Message(key="pet", title=title, message=message, tag="pet-care", critical=True), targets)


async def notify_house_check(title: str, message: str, tag: str = "house-check") -> None:
    targets = await household_phones()
    if not targets or not await phone_notifier.send(notifier.Message(key=tag, title=title, message=message, tag=tag), targets):
        raise RuntimeError("No phone took the alert")


mode_keeper = home_modes.ModeKeeper(data_file("modes.json"), ha_client.call_service, lambda: night_routine(ha_client), notify=notify_household)
panel_lock.configure(mode=lambda: mode_keeper.state()["mode"], state=ha_client.state)
rule_engine = house_rules.RuleEngine(
    data_file("rules.json"), ha_client.call_service, house_rules.household_sender(household_phones, phone_notifier),
    set_mode=lambda mode, states: mode_keeper.set_mode(mode, states, home_modes.settings_from_overrides(load_overrides()), manual=True),
    get_mode=lambda: mode_keeper.state()["mode"], get_phones=lambda: home_modes.settings_from_overrides(load_overrides()).phones,
    get_states=ha_client.states, presence_path=data_file("presence.json"),
)


async def entity_origins() -> dict[str, str]:
    """Entity to integration; empty until the registry can be read, which only skips the silent-hub check."""
    with contextlib.suppress(ConnectionError, RuntimeError, asyncio.TimeoutError):
        await registry_snapshot.get()
    return registry_snapshot.origins


silence_watch = silence.SilenceWatch(notify=notify_house_check)
wear_notes = wear.NoteLog(data_file("wear-note.json"))
laundry_watch = laundry.Laundry(data_file("laundry.json"), notify=lambda title, message: notify_house_check(title, message, "laundry"))
storm_log = storm.PrepLog(data_file("storm-prep.json"), notify=lambda title, message: notify_house_check(title, message, "storm"))


hatch_keeper = hatch.HatchKeeper(
    get_states=ha_client.states,
    call_service=ha_client.call_service,
    get_zone=lambda: local_time.home_zone(ha_client.config),
    get_overrides=load_overrides,
)


async def weekly_wear_note() -> None:
    """One Sunday note on what is slowly failing, into the inbox."""
    while True:
        try:
            local = datetime.now(await local_time.home_zone(ha_client.config))
            if wear_notes.due(local):
                written = wear.note(await home_checks.wearing())
                if written:
                    inbox.post("system", *written, "info", key="wear-week", occurrence=local.date().isoformat())
                wear_notes.sent(local.date())
        except Exception:  # noqa: BLE001 - tried again next pass
            logger.warning("The weekly wear note failed", exc_info=True)
        await asyncio.sleep(30 * 60)


async def storm_notes() -> None:
    """Says once when weather worth preparing for enters the forecast."""
    while True:
        try:
            prep = await home_checks.storm()
            await storm_log.tell(prep["weather"], prep["rows"], quiet=mode_keeper.state()["mode"] == "night")
        except Exception:  # noqa: BLE001 - tried again next pass
            logger.warning("The storm check failed", exc_info=True)
        await asyncio.sleep(20 * 60)


daily_archive = ai_facts.DailyArchive(data_file("ai-daily.json"))


async def archive_finished_days(today: date, zone: Any) -> None:
    """Saves each finished day's switching before the recorder forgets it (see ai_facts)."""
    if not daily_archive.needs(today):
        return
    states = await ha_client.states()
    registry = (await registry_snapshot.get())["entities"]
    picked = ai_facts.pick_switching(states, registry, ai_facts.Redactor(states))
    ids = list(picked)
    points: dict[str, list[tuple[float, str]]] = {}
    for start in range(0, len(ids), 40):
        batch = ids[start:start + 40]
        points.update(_points_by_entity(await ha_client.history_many(batch, ai_facts.RECORDER_DAYS * 24), batch))
    if ids and not any(points.values()):
        return  # the recorder is still starting: ask again next pass rather than save an empty day
    daily_archive.merge({entity_id: ai_facts.day_counts(points[entity_id], picked[entity_id]["on"], zone, today) for entity_id in ids}, today)


async def gather_review(kind: str, today: date, zone: Any) -> ai_review.Gathered:
    """Everything one AI review is written from. The names in the notes are cleaned like the facts."""
    states = await ha_client.states()
    registry = (await registry_snapshot.get())["entities"]
    clean = ai_facts.Redactor(states).clean
    notes = [f"House watch: {stat['label'].lower()}, {stat['value']} this week and {stat['previous']} last week"
             for stat in weekly.weekly_report(house_watcher.report_journal(), house_watcher.actions, time.time())["stats"] if stat["value"] or stat["previous"]]
    notes += [f"{clean(item.name)}: {item.detail}" for item in house_watch.findings(states)[:8]]
    notes += [f"{clean(row['name'])} battery at {row['level']}%" for row in habits.batteries(states, battery_log.load())[:6]]
    dropping: dict[str, Any] = {}
    for row in (await _optional(device_dropouts(7, ha_client)) or {}).get("devices", []):
        name = clean(row["name"])
        # One device drops with all its settings ("Dyson", "Dyson Night Mode"): keep the first of each.
        if row.get("kind") == "device" and not any(name.split()[:2] == other.split()[:2] for other in dropping):
            dropping[name] = row["perDay"]
    notes += [f"{name} drops offline about {per_day} times a day" for name, per_day in list(dropping.items())[:5]]
    return await ai_review.gather_facts(
        kind, today, zone, states=states, registry=registry, meter=load_overrides().get("wholeHomeEnergyEntity"),
        fetch_statistics=fetch_statistics, archive=daily_archive, notes=notes,
    )


reviewer = ai_review.Reviewer(data_file("ai-reviews.json"), ai_review.Sources(
    gather=gather_review, archive=archive_finished_days, get_zone=lambda: local_time.home_zone(ha_client.config), get_client=get_http_client,
    announce=lambda report: inbox.post("system", "Your monthly house review is ready" if report["kind"] == "month" else "Your weekly house review is ready", report["headline"], "info", key=f"ai-review:{report['kind']}"),
))


computer_load = host_load.HostLoad()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    house_watch.apply_settings(house_watch.settings_from_overrides(load_overrides()))
    task = asyncio.create_task(bridge.run())
    # Runs server-side so lights and sprinklers still get switched off when no tablet is awake.
    watchdog_task = asyncio.create_task(house_watcher.run()) if settings.configured else None
    notifier_task = asyncio.create_task(phone_notifier.run()) if settings.configured else None
    hatch_task = asyncio.create_task(hatch_keeper.run()) if settings.configured else None
    discovery_task = asyncio.create_task(device_finder.run()) if settings.configured else None
    log_task = asyncio.create_task(house_log.start(bridge, lambda: local_time.home_zone(ha_client.config))) if settings.configured else None
    review_task = asyncio.create_task(reviewer.run()) if settings.configured else None
    wear_task = asyncio.create_task(weekly_wear_note()) if settings.configured else None
    storm_task = asyncio.create_task(storm_notes()) if settings.configured else None
    load_task = asyncio.create_task(computer_load.run())
    if settings.configured:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(bridge.wait_until_connected(), timeout=5)
    yield
    await bridge.stop()
    for background in (task, watchdog_task, notifier_task, hatch_task, discovery_task, log_task, review_task, wear_task, storm_task, load_task):
        if background is None:
            continue
        background.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await background
    await ha_client.close()
    await close_http_client()
    await close_photos_http_client()


app = FastAPI(title="Home Panel", version=addon_version(), lifespan=lifespan, default_response_class=ORJSONResponse)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# JSON from the API shrinks five to ten times; small replies are not worth the work. Built files
# arrive precompressed (fast.PrecompressedStaticFiles) and pass through untouched.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
app.include_router(flights_router)
app.include_router(photos_router)
app.include_router(pictures.router)
app.include_router(inbox.router)
app.include_router(house_log.router)
app.include_router(panel_lock.router)
app.add_exception_handler(panel_lock.PinRequired, panel_lock.pin_required_handler)
app.include_router(holiday_lights.build_router(holiday_keeper, ha_client.states, lambda: holiday_lights.home_now(ha_client.config), lambda: config_response(load_overrides())["energyRatePerKwh"]))
app.include_router(system_status.build_router(system_status.Sources(
    get_states=ha_client.states, get_registry=registry_snapshot.get, get_about=lambda: about.about(addon_version(), Path(__file__).resolve().parents[2] / "CHANGELOG.md"), get_health=lambda: health(ha_client),
    get_ha_config=ha_client.config, get_discovery=device_finder.snapshot, get_overrides=load_overrides, raw_get=ha_client.raw_get, data_dir=data_file("x").parent,
)))
app.include_router(house_rules.build_router(rule_engine))


def _json_safe(value: Any) -> Any:
    """Replace non-finite floats so a validation error about them can itself be serialised."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, error: RequestValidationError) -> JSONResponse:
    # FastAPI's default 422 body echoes the rejected `input`. Python's JSON parser accepts `NaN`,
    # pydantic then (correctly) refuses it -- and the default handler falls over trying to write
    # `NaN` back into a strict-JSON response, turning a 422 into a 500. Same body, made encodable.
    return JSONResponse(status_code=422, content={"detail": _json_safe(jsonable_encoder(error.errors()))})


def get_client() -> HomeAssistantClient:
    return ha_client


def require_configuration() -> None:
    if not settings.configured:
        raise HTTPException(503, "Set HA_URL and HA_TOKEN, or run as a Home Assistant add-on")


app.include_router(ai_review.build_router(reviewer, [Depends(require_configuration)]))


async def _run_calls(calls: dict[tuple[str, str], list[str]]) -> list[dict[str, str]]:
    failures: list[dict[str, str]] = []
    for (domain, service), entity_ids in calls.items():
        await run_group(ha_client, domain, service, entity_ids, [], failures)
    return failures


async def _forecast_for(states: list[dict[str, Any]]) -> Any:
    location = home_location(states)
    return await _safe(weather_advice.fetch_forecast(get_http_client(), *location)) if location else None


async def _garage_wear(states: list[dict[str, Any]]) -> Any:
    door = next((str(entity["entity_id"]) for entity in states if silence.kind_of(entity) == "garage"), None)
    return await _optional(garage_health_now(ha_client, door, states)) if door else None


async def _history_points_for(ids: list[str], hours: int) -> dict[str, list[tuple[float, str]]]:
    found: dict[str, list[tuple[float, str]]] = {}
    for start in range(0, len(ids), 40):
        batch = ids[start:start + 40]
        found.update(_points_by_entity(await ha_client.history_many(batch, hours), batch))
    return found


home_checks = household.Household(household.Sources(
    get_states=lambda: ha_client.states(), get_origins=entity_origins, get_history=_history_points_for,
    get_statistics=lambda ids, days: fetch_statistics(ids, days), get_zone=lambda: local_time.home_zone(ha_client.config),
    get_imperial=lambda: local_time.home_is_imperial(ha_client.config), get_bins=lambda: bins_status_now(ha_client),
    get_night_start=lambda: home_modes.settings_from_overrides(load_overrides()).night_start,
    get_departure=lambda: _optional(car_departure(ha_client)), get_forecast=_forecast_for,
    get_rooms=lambda: room_balance_insight(7, ha_client), get_dropouts=lambda: _optional(device_dropouts(7, ha_client)),
    get_fridge=lambda: _optional(fridge_insight(ha_client)), get_garage=_garage_wear, run_calls=_run_calls,
), silence_watch, rule_engine, suggestions.Dismissed(data_file("rule-suggestions.json")), comfort.ChangeLog(data_file("comfort-log.json")), laundry_watch, storm_log)
app.include_router(household.build_router(home_checks, [Depends(require_configuration)]))


def upstream_error(error: httpx.HTTPError) -> HTTPException:
    status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else 502
    if status == 401:
        # Forwarding Home Assistant's 401 would tell the browser *it* is unauthenticated, which is
        # both wrong (this app has no login) and misleading -- it is the backend's token that HA
        # refused. A 502 with the real reason points whoever reads it at the right fix.
        return HTTPException(502, "Home Assistant rejected the backend's token")
    return HTTPException(status, "Home Assistant request failed")


def weather_upstream_error(error: httpx.HTTPError) -> HTTPException:
    status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else 502
    return HTTPException(status, "External weather request failed")


def entity_name(entity: dict[str, Any]) -> str:
    attributes = entity.get("attributes")
    friendly_name = attributes.get("friendly_name", "") if isinstance(attributes, dict) else ""
    return f"{entity.get('entity_id', '')} {friendly_name}".lower().replace(" ", "_")


def safe_lighting_switch(entity: dict[str, Any]) -> bool:
    entity_id = str(entity.get("entity_id", ""))
    searchable = entity_name(entity)
    return (
        entity_id.startswith("switch.")
        and entity.get("state") == "on"
        and any(term in searchable for term in ("light", "lighting", "lamp"))
        and not any(term in searchable for term in NIGHT_MODE_PROTECTED_TERMS)
    )


async def run_group(
    client: HomeAssistantClient,
    domain: str,
    service: str,
    entity_ids: list[str],
    completed: list[str],
    failures: list[dict[str, str]],
) -> None:
    if not entity_ids:
        return
    try:
        await client.call_service(domain, service, {"entity_id": entity_ids})
        completed.extend(entity_ids)
    except httpx.HTTPError as error:
        failures.append({"action": f"{domain}.{service}", "detail": str(upstream_error(error).detail)})


def weather_code_label(code: int) -> str:
    labels = {
        0: "clear sky",
        1: "mainly clear",
        2: "partly cloudy",
        3: "overcast",
        45: "fog",
        48: "depositing rime fog",
        51: "light drizzle",
        53: "drizzle",
        55: "dense drizzle",
        56: "light freezing drizzle",
        57: "dense freezing drizzle",
        61: "slight rain",
        63: "rain",
        65: "heavy rain",
        66: "light freezing rain",
        67: "heavy freezing rain",
        71: "slight snowfall",
        73: "snowfall",
        75: "heavy snowfall",
        77: "snow grains",
        80: "slight rain showers",
        81: "rain showers",
        82: "violent rain showers",
        85: "slight snow showers",
        86: "heavy snow showers",
        95: "thunderstorm",
        96: "thunderstorm with hail",
        99: "thunderstorm with heavy hail",
    }
    return labels.get(code, "unknown")


def build_hourly_rows(hourly: dict[str, list[Any]]) -> list[dict[str, Any]]:
    times = hourly.get("time", [])
    temperatures = hourly.get("temperature_2m", [])
    rain_probabilities = hourly.get("precipitation_probability", [])
    precipitation = hourly.get("precipitation", [])
    codes = hourly.get("weather_code", [])
    uv_index = hourly.get("uv_index", [])
    wind_speeds = hourly.get("wind_speed_10m", [])

    rows: list[dict[str, Any]] = []
    for idx, time_value in enumerate(times):
        rows.append(
            {
                "time": time_value,
                "temperature": temperatures[idx] if idx < len(temperatures) else None,
                "rainChance": rain_probabilities[idx] if idx < len(rain_probabilities) else None,
                "precipitation": precipitation[idx] if idx < len(precipitation) else None,
                "weatherCode": codes[idx] if idx < len(codes) else None,
                "condition": weather_code_label(int(codes[idx])) if idx < len(codes) and isinstance(codes[idx], (int, float)) else "unknown",
                "uv": uv_index[idx] if idx < len(uv_index) else None,
                "windSpeed": wind_speeds[idx] if idx < len(wind_speeds) else None,
            }
        )
    return rows


def build_daily_rows(daily: dict[str, list[Any]]) -> list[dict[str, Any]]:
    dates = daily.get("time", [])
    max_temps = daily.get("temperature_2m_max", [])
    min_temps = daily.get("temperature_2m_min", [])
    rain_sum = daily.get("precipitation_sum", [])
    rain_probability_max = daily.get("precipitation_probability_max", [])
    uv_max = daily.get("uv_index_max", [])
    codes = daily.get("weather_code", [])
    sunrise = daily.get("sunrise", [])
    sunset = daily.get("sunset", [])

    rows: list[dict[str, Any]] = []
    for idx, date_value in enumerate(dates):
        code_value = codes[idx] if idx < len(codes) else None
        rows.append(
            {
                "date": date_value,
                "temperatureMax": max_temps[idx] if idx < len(max_temps) else None,
                "temperatureMin": min_temps[idx] if idx < len(min_temps) else None,
                "rainTotal": rain_sum[idx] if idx < len(rain_sum) else None,
                "rainChance": rain_probability_max[idx] if idx < len(rain_probability_max) else None,
                "uvMax": uv_max[idx] if idx < len(uv_max) else None,
                "weatherCode": code_value,
                "condition": weather_code_label(int(code_value)) if isinstance(code_value, (int, float)) else "unknown",
                "sunrise": sunrise[idx] if idx < len(sunrise) else None,
                "sunset": sunset[idx] if idx < len(sunset) else None,
            }
        )
    return rows


@app.get("/api/health")
async def health(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    connected = bridge.connected if settings.configured else await client.health()
    return {
        "status": "ok" if connected else "degraded",
        "home_assistant": {
            "configured": settings.configured,
            "connected": connected,
            # True while Home Assistant is refusing the token: a configuration problem the
            # reconnect loop cannot fix on its own, as opposed to a plain outage.
            "auth_failed": bridge.auth_failed,
        },
    }


# The household's flat-rate tariff: delivery $0.022546 + transmission $0.020688 + base power
# $0.0659 per kWh, plus a $32.50 monthly service availability charge.
TARIFF_RATE_PER_KWH = 0.109134
TARIFF_FIXED_MONTHLY = 32.50


def default_energy_rate() -> float:
    """Fallback $/kWh when nobody has set one, overridable per install without a rebuild."""
    try:
        return float(os.getenv("ENERGY_RATE_PER_KWH", "") or TARIFF_RATE_PER_KWH)
    except ValueError:
        return TARIFF_RATE_PER_KWH


def default_fixed_monthly() -> float:
    try:
        return float(os.getenv("ENERGY_FIXED_MONTHLY", "") or TARIFF_FIXED_MONTHLY)
    except ValueError:
        return TARIFF_FIXED_MONTHLY


def config_response(overrides: dict[str, Any]) -> dict[str, Any]:
    # `is None` rather than truthiness: an empty Night Mode list means "touch no lights" and a rate
    # of 0.0 means "free electricity" (solar households) -- both are deliberate settings that an
    # `or` would silently replace with the defaults on every read.
    lights = overrides.get("nightModeIndoorLights")
    rate = overrides.get("energyRatePerKwh")
    ignored = overrides.get("ignoredEntityIds")
    watch = house_watch.settings_from_overrides(overrides)
    return {
        "sections": overrides.get("sections"),
        "nightModeIndoorLights": sorted(NIGHT_MODE_INDOOR_LIGHTS_DEFAULT) if lights is None else lights,
        "energyRatePerKwh": default_energy_rate() if rate is None else rate,
        "wholeHomeEnergyEntity": overrides.get("wholeHomeEnergyEntity") or None,
        "energyFixedMonthly": default_fixed_monthly() if overrides.get("energyFixedMonthly") is None else overrides["energyFixedMonthly"],
        "ignoredEntityIds": [] if ignored is None else ignored,
        "lightAutoOffMinutes": round(watch.light_auto_off_s / 60),
        "lightAutoOffExcludedIds": sorted(watch.light_excluded_ids),
        "binSchedule": bins.schedule_as_dict(bins.schedule_from_overrides(overrides)),
        "notifications": notifier.settings_as_dict(notifier.settings_from_overrides(overrides)),
        "morningRun": morning_run.settings_as_dict(morning_run.settings_from_overrides(overrides)),
        "homeModes": home_modes.settings_as_dict(home_modes.settings_from_overrides(overrides)),
        "hatchSchedule": hatch.settings_as_dict(hatch.settings_from_overrides(overrides)),
        # Never the password: this response is cached by browsers and read by every screen.
        "guestWifi": guest_wifi_summary(overrides.get("guestWifi")),
        "quickLinks": overrides.get("quickLinks") or [],
    }


def guest_wifi_summary(stored: Any) -> dict[str, Any] | None:
    if not isinstance(stored, dict) or not stored.get("ssid"):
        return None
    return {
        "ssid": stored["ssid"],
        "security": stored.get("security", "WPA"),
        "hidden": bool(stored.get("hidden")),
        "hasPassword": bool(stored.get("password")),
    }


@app.get("/api/config")
async def get_dashboard_config() -> dict[str, Any]:
    return config_response(load_overrides())


@app.put("/api/config", dependencies=[Depends(panel_lock.require_unlock("settings"))])
async def put_dashboard_config(payload: DashboardConfigPayload) -> dict[str, Any]:
    if payload.guestWifi is not None:
        wifi = payload.guestWifi
        if wifi.security == "nopass":
            wifi.password = ""
        elif wifi.password is None:
            # An edit that leaves the password box empty keeps the one already stored.
            stored = (load_overrides().get("guestWifi") or {}).get("password")
            if not stored:
                raise HTTPException(422, "Enter the Wi-Fi password")
            wifi.password = stored
    saved = save_overrides(payload)
    house_watch.apply_settings(house_watch.settings_from_overrides(saved))
    return config_response(saved)


@app.get("/api/wifi")
async def guest_wifi() -> JSONResponse:
    """The Wi-Fi details for the Share Wi-Fi sheet. Fetched only when the sheet opens and never
    cached; the panel is LAN-only by design, the same as every other control on it."""
    stored = load_overrides().get("guestWifi")
    headers = {"Cache-Control": "no-store"}
    if not isinstance(stored, dict) or not stored.get("ssid"):
        return JSONResponse({"configured": False}, headers=headers)
    return JSONResponse({
        "configured": True,
        "ssid": stored["ssid"],
        "password": stored.get("password") or "",
        "security": stored.get("security", "WPA"),
        "hidden": bool(stored.get("hidden")),
    }, headers=headers)


@app.get("/api/about")
async def about_this_panel() -> dict[str, Any]:
    """The running version and the day it was released (shown at the top of Settings)."""
    return about.about(addon_version(), Path(__file__).resolve().parents[2] / "CHANGELOG.md")


class StableImportRequest(BaseModel):
    source: str = Field(min_length=8, max_length=200)


@app.post("/api/import/stable", dependencies=[Depends(panel_lock.require_unlock("settings"))])
async def import_from_stable(request: StableImportRequest) -> dict[str, Any]:
    """Copies the household's settings from the stable Home Panel (read-only on its side)."""
    try:
        chosen, skipped, base = await stable_import.read_stable(request.source)
    except stable_import.ImportRefused as error:
        raise HTTPException(422, str(error)) from error
    if chosen:
        saved = save_overrides(DashboardConfigPayload(**chosen))
        house_watch.apply_settings(house_watch.settings_from_overrides(saved))
    return stable_import.summary(chosen, skipped, base)


@app.get("/api/links")
async def quick_links() -> JSONResponse:
    """The named addresses the Share button shows as QR codes. Fetched when the sheet opens."""
    links = load_overrides().get("quickLinks") or []
    return JSONResponse({"links": links}, headers={"Cache-Control": "no-store"})


@app.delete("/api/config", dependencies=[Depends(panel_lock.require_unlock("settings"))])
async def delete_dashboard_config() -> dict[str, Any]:
    clear_overrides()
    house_watch.apply_settings(house_watch.settings_from_overrides({}))
    return config_response({})


@app.get("/api/states", dependencies=[Depends(require_configuration)])
async def states(client: HomeAssistantClient = Depends(get_client)) -> Response:
    try:
        return fast.json_response(fast.slim_states(await client.states()))
    except httpx.HTTPError as error:
        raise upstream_error(error) from error


@app.get("/api/states/{entity_id}", dependencies=[Depends(require_configuration)])
async def state(entity_id: str, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    try:
        return await client.state(entity_id)
    except httpx.HTTPError as error:
        raise upstream_error(error) from error


@app.get("/api/registry", dependencies=[Depends(require_configuration)])
async def registry() -> dict[str, Any]:
    """Joined entity/device/area registry metadata -- see docs/auto-entity-discovery.md.

    Consumed by useEntityDiscovery to tell a diagnostic sensor apart from a tile worth proposing;
    `/api/states` carries none of that, which is why this goes over the WebSocket API instead.
    """
    try:
        return await registry_snapshot.get()
    except (RuntimeError, TimeoutError, ConnectionError) as error:
        # ConnectionError is what the bridge raises when its socket drops mid-command; without it
        # here that surfaced as a 500 instead of the 502 every other upstream failure gets.
        raise HTTPException(502, f"Home Assistant registry request failed: {error}") from error


class ModeRequest(BaseModel):
    mode: str


@app.get("/api/modes")
async def home_mode() -> dict[str, Any]:
    return {**mode_keeper.state(), "settings": home_modes.settings_as_dict(home_modes.settings_from_overrides(load_overrides()))}


@app.post("/api/modes", dependencies=[Depends(require_configuration), Depends(panel_lock.guard_mode_change)])
async def set_home_mode(request: ModeRequest) -> dict[str, Any]:
    if request.mode not in home_modes.MODES:
        raise HTTPException(422, f"Unknown mode: {request.mode}")
    try:
        states = await ha_client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    await mode_keeper.set_mode(request.mode, states, home_modes.settings_from_overrides(load_overrides()), manual=True)
    return await home_mode()


class DiscoveryDecision(BaseModel):
    key: str
    sectionId: str | None = None
    label: str | None = None


@app.get("/api/discovery")
async def discovery_state() -> dict[str, Any]:
    """Devices waiting for approval, and the tiles approved so far."""
    return device_finder.snapshot()


@app.post("/api/discovery/approve")
async def discovery_approve(decision: DiscoveryDecision) -> dict[str, Any]:
    try:
        tile = await device_finder.approve(decision.key, decision.sectionId or "", decision.label)
    except KeyError as error:
        raise HTTPException(404, "That device is no longer waiting for approval") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return {"tile": tile, **device_finder.snapshot()}


@app.post("/api/discovery/dismiss")
async def discovery_dismiss(decision: DiscoveryDecision) -> dict[str, Any]:
    await device_finder.dismiss(decision.key)
    return device_finder.snapshot()


class TileDecision(BaseModel):
    entityId: str = Field(pattern=r"^[a-z0-9_]+\.[a-z0-9_]+$")
    hidden: bool = True


@app.post("/api/discovery/hide")
async def discovery_hide(decision: TileDecision) -> dict[str, Any]:
    await device_finder.hide(decision.entityId, decision.hidden)
    return device_finder.snapshot()


@app.post("/api/discovery/keep")
async def discovery_keep(decision: TileDecision) -> dict[str, Any]:
    await device_finder.keep(decision.entityId)
    return device_finder.snapshot()


@app.delete("/api/discovery/tiles/{entity_id}")
async def discovery_remove_tile(entity_id: str) -> dict[str, Any]:
    await device_finder.remove_tile(entity_id)
    return device_finder.snapshot()


@app.get("/api/entity-picture/{entity_id}", dependencies=[Depends(require_configuration)])
async def entity_picture(entity_id: str, client: HomeAssistantClient = Depends(get_client)) -> Response:
    try:
        entity = await client.state(entity_id)
    except httpx.HTTPError as error:
        raise upstream_error(error) from error

    picture = entity.get("attributes", {}).get("entity_picture")
    if not picture or not isinstance(picture, str):
        raise HTTPException(404, "Entity has no picture")

    if picture.startswith("/") and not picture.startswith("//"):
        # A Home-Assistant-relative path (`/api/media_player_proxy/...`, `/api/image/...`) needs
        # the backend's token, which is exactly why the browser goes through this route at all.
        try:
            response = await client.raw_get(picture)
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise upstream_error(error) from error
        if len(response.content) > ENTITY_PICTURE_MAX_BYTES:
            raise HTTPException(502, "Entity picture is too large to proxy")
        body = response.content
        media_type = response.headers.get("content-type", "image/jpeg")
    elif picture.startswith(("http://", "https://")):
        # Absolute URLs (Spotify/Sonos album art, camera snapshots on other hosts) must go out on
        # a *plain* client: the HA client attaches the token to every request it makes, and
        # sending that bearer token to whatever CDN an integration named would leak it.
        body, media_type = await _fetch_external_picture(picture)
    else:
        raise HTTPException(404, "Entity picture is not a fetchable URL")

    return Response(
        content=body,
        media_type=media_type,
        # Album art changes with the track, so this is short; `private` because the browser cache
        # is the only place it belongs (the response depends on which HA this backend talks to).
        headers={"Cache-Control": "private, max-age=300"},
    )


# Album art and camera stills are well under a megabyte; the cap stops a misbehaving upstream
# (or a huge camera snapshot) from being buffered whole into memory on every poll.
ENTITY_PICTURE_MAX_BYTES = 5 * 1024 * 1024


async def _fetch_external_picture(url: str) -> tuple[bytes, str]:
    """Streamed so the size cap aborts the download instead of just rejecting it afterwards."""
    try:
        async with get_http_client().stream("GET", url, follow_redirects=True, timeout=15) as response:
            response.raise_for_status()
            media_type = response.headers.get("content-type", "image/jpeg")
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > ENTITY_PICTURE_MAX_BYTES:
                    raise HTTPException(502, "Entity picture is too large to proxy")
                chunks.append(chunk)
    except httpx.HTTPError as error:
        status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else 502
        raise HTTPException(status if 400 <= status < 600 else 502, "Entity picture request failed") from error
    return b"".join(chunks), media_type


@app.get("/api/weather/external")
async def external_weather(latitude: float, longitude: float, units: str = "imperial") -> dict[str, Any]:
    # open-meteo answers in Celsius/km-h/mm unless told otherwise, which put 27° next to the
    # dashboard's own 81 °F on the same screen. The caller states which system it renders in.
    imperial = units.lower() != "metric"
    query = {
        "latitude": latitude,
        "longitude": longitude,
        "temperature_unit": "fahrenheit" if imperial else "celsius",
        "wind_speed_unit": "mph" if imperial else "kmh",
        "precipitation_unit": "inch" if imperial else "mm",
        "current": ",".join(
            [
                "temperature_2m",
                "relative_humidity_2m",
                "apparent_temperature",
                "precipitation",
                "weather_code",
                "wind_speed_10m",
                "wind_gusts_10m",
                "uv_index",
                "is_day",
            ]
        ),
        "hourly": ",".join(
            [
                "temperature_2m",
                "precipitation_probability",
                "precipitation",
                "weather_code",
                "uv_index",
                "wind_speed_10m",
            ]
        ),
        "daily": ",".join(
            [
                "weather_code",
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_sum",
                "precipitation_probability_max",
                "uv_index_max",
                "sunrise",
                "sunset",
            ]
        ),
        "timezone": "auto",
        "forecast_days": 7,
    }

    url = f"https://api.open-meteo.com/v1/forecast?{urlencode(query)}"
    try:
        # Shared, keep-alive client rather than a fresh connection per call -- every open city
        # weather sheet and the Weather section's own poll hit this endpoint repeatedly.
        response = await get_http_client().get(url, timeout=8)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise weather_upstream_error(error) from error

    payload = response.json()
    current = payload.get("current", {}) if isinstance(payload, dict) else {}
    hourly = payload.get("hourly", {}) if isinstance(payload, dict) else {}
    daily = payload.get("daily", {}) if isinstance(payload, dict) else {}

    hourly_rows = build_hourly_rows(hourly if isinstance(hourly, dict) else {})
    daily_rows = build_daily_rows(daily if isinstance(daily, dict) else {})
    current_weather_code = current.get("weather_code")

    return {
        "provider": "open-meteo",
        "units": "imperial" if imperial else "metric",
        "temperatureUnit": "°F" if imperial else "°C",
        "windUnit": "mph" if imperial else "km/h",
        "precipitationUnit": "in" if imperial else "mm",
        "latitude": payload.get("latitude"),
        "longitude": payload.get("longitude"),
        "timezone": payload.get("timezone"),
        "current": {
            "time": current.get("time"),
            "temperature": current.get("temperature_2m"),
            "apparentTemperature": current.get("apparent_temperature"),
            "humidity": current.get("relative_humidity_2m"),
            "precipitation": current.get("precipitation"),
            "windSpeed": current.get("wind_speed_10m"),
            "windGusts": current.get("wind_gusts_10m"),
            "uv": current.get("uv_index"),
            "isDay": current.get("is_day"),
            "weatherCode": current_weather_code,
            "condition": weather_code_label(int(current_weather_code)) if isinstance(current_weather_code, (int, float)) else "unknown",
        },
        "hourly": hourly_rows,
        "daily": daily_rows,
    }


@app.post("/api/services/{domain}/{service}", dependencies=[Depends(require_configuration), Depends(panel_lock.guard_service)])
async def call_service(
    domain: str,
    service: str,
    data: dict[str, Any],
    client: HomeAssistantClient = Depends(get_client),
) -> list[dict[str, Any]]:
    if not service_allowed(domain, service):
        raise HTTPException(403, f"Service {domain}.{service} is not allowed from the dashboard")
    try:
        if settings.configured:
            return await bridge.call_service(domain, service, data)
        return await client.call_service(domain, service, data)
    except (httpx.HTTPError, ConnectionError, RuntimeError, asyncio.TimeoutError) as error:
        if not isinstance(error, httpx.HTTPError):
            raise HTTPException(502, str(error)) from error
        raise upstream_error(error) from error


@app.post("/api/actions/night-mode", dependencies=[Depends(require_configuration), Depends(panel_lock.require_unlock("routines"))])
async def night_mode(
    request: NightModeRequest,
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    if not request.confirm:
        raise HTTPException(400, "Night Mode requires explicit confirmation")
    return await night_routine(client)


async def night_routine(client: HomeAssistantClient) -> dict[str, Any]:
    """Locks, the garage and indoor lights: shared by the Night Mode button and the Night home mode."""
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error

    unavailable_states = {"unavailable", "unknown"}
    locks = [
        str(entity["entity_id"])
        for entity in all_states
        if str(entity.get("entity_id", "")).startswith("lock.")
        and entity.get("state") not in unavailable_states | {"locked"}
    ]
    skipped_locks = [
        str(entity["entity_id"])
        for entity in all_states
        if str(entity.get("entity_id", "")).startswith("lock.")
        and entity.get("state") in unavailable_states
    ]
    garages = [
        str(entity["entity_id"])
        for entity in all_states
        if str(entity.get("entity_id", "")).startswith("cover.")
        and entity.get("state") in {"open", "opening"}
        and (
            str(entity.get("attributes", {}).get("device_class", "")) == "garage"
            or "garage" in entity_name(entity)
            or "garrage" in entity_name(entity)
        )
    ]
    # Same `is None` rule as config_response: an explicitly empty list means "Night Mode turns off
    # no lights", not "use the bundled defaults".
    configured_lights = load_overrides().get("nightModeIndoorLights")
    indoor_lights = set(NIGHT_MODE_INDOOR_LIGHTS_DEFAULT if configured_lights is None else configured_lights)
    lights = [
        str(entity["entity_id"])
        for entity in all_states
        if entity.get("entity_id") in indoor_lights and entity.get("state") == "on"
    ]
    switches = [str(entity["entity_id"]) for entity in all_states if safe_lighting_switch(entity)]

    locked: list[str] = []
    garages_closed: list[str] = []
    lights_off: list[str] = []
    switches_off: list[str] = []
    failures: list[dict[str, str]] = []
    await run_group(client, "lock", "lock", locks, locked, failures)
    await run_group(client, "cover", "close_cover", garages, garages_closed, failures)
    await run_group(client, "light", "turn_off", lights, lights_off, failures)
    await run_group(client, "switch", "turn_off", switches, switches_off, failures)

    return {
        "status": "partial" if failures else "completed",
        "locked": locked,
        "garagesClosed": garages_closed,
        "lightsTurnedOff": lights_off,
        "switchesTurnedOff": switches_off,
        "skippedUnavailableLocks": skipped_locks,
        "failures": failures,
    }


class LeftOnRequest(BaseModel):
    confirm: bool = False


@app.post("/api/actions/turn-off-left-on", dependencies=[Depends(require_configuration)])
async def turn_off_left_on(
    request: LeftOnRequest,
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    """Switches off every light, speaker, sprinkler and space heater house watch says was left on.

    The list is worked out again here rather than taken from the page, so a stale panel can only
    ever switch off what is still left on now.
    """
    if not request.confirm:
        raise HTTPException(400, "Turning things off requires explicit confirmation")
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error

    grouped: dict[tuple[str, str], list[str]] = {}
    for domain, service, entity_id in house_watch.switch_off_targets(all_states):
        grouped.setdefault((domain, service), []).append(entity_id)
    turned_off: list[str] = []
    failures: list[dict[str, str]] = []
    for (domain, service), entity_ids in grouped.items():
        await run_group(client, domain, service, entity_ids, turned_off, failures)
    return {"status": "partial" if failures else "completed", "turnedOff": turned_off, "failures": failures}


def _parse_history_point(row: dict[str, Any]) -> tuple[float, str] | None:
    stamp = row.get("last_changed") or row.get("last_updated")
    if not isinstance(stamp, str):
        return None
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.timestamp(), str(row.get("state", ""))


def _hour_bucket(timestamp: float) -> int:
    return int(timestamp // 3600) * 3600


@app.get("/api/insights/network", dependencies=[Depends(require_configuration)])
async def network_insights(
    hours: int = 24,
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    """Hourly average download/upload speed and connected-device count over the recent window.

    Home Assistant has no "clients online" sensor -- the router publishes one device_tracker per
    client instead -- so the count is reconstructed by replaying those trackers' state changes and
    counting how many were `home` during each hour.
    """
    window = max(1, min(hours, 168))
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error

    speed_ids = [
        entity_id
        for entity_id in ("sensor.cbr750_gateway_download_speed", "sensor.cbr750_gateway_upload_speed")
        if any(entity.get("entity_id") == entity_id for entity in all_states)
    ]
    tracker_ids = [
        str(entity["entity_id"])
        for entity in all_states
        if str(entity.get("entity_id", "")).startswith("device_tracker.")
    ]

    # Connectivity signals for outage detection. The WAN binary_sensor is the
    # direct answer; the external IP corroborates a reconnect that the polled
    # sensor may have slept through. Device-tracker connectivity sensors are
    # deliberately excluded -- a `connectivity` device_class on some gadget
    # tracks *that gadget's* wifi, not the internet, and flapping IoT devices
    # would otherwise register as internet outages.
    wan_ids = [
        entity_id
        for entity_id in ("binary_sensor.cbr750_gateway_wan_status",)
        if any(entity.get("entity_id") == entity_id for entity in all_states)
    ]
    ip_ids = [
        entity_id
        for entity_id in ("sensor.cbr750_gateway_external_ip",)
        if any(entity.get("entity_id") == entity_id for entity in all_states)
    ]

    requested = speed_ids + wan_ids + ip_ids + tracker_ids
    series: list[list[dict[str, Any]]] = []
    if requested:
        try:
            series = await client.history_many(requested, window)
        except httpx.HTTPError as error:
            raise upstream_error(error) from error

    by_entity: dict[str, list[dict[str, Any]]] = {}
    for rows in series:
        if not rows:
            continue
        entity_id = str(rows[0].get("entity_id", ""))
        if entity_id:
            by_entity[entity_id] = rows

    now = datetime.now(timezone.utc).timestamp()
    first_bucket = _hour_bucket(now - window * 3600)
    buckets = [first_bucket + index * 3600 for index in range(window + 1)]

    def speed_averages(entity_id: str) -> dict[int, float]:
        totals: dict[int, list[float]] = {}
        for row in by_entity.get(entity_id, []):
            parsed = _parse_history_point(row)
            if not parsed:
                continue
            moment, raw = parsed
            try:
                value = float(raw)
            except ValueError:
                continue
            # The router reports KiB/s; the dashboard speaks Mbps everywhere else.
            totals.setdefault(_hour_bucket(moment), []).append(value * 8 / 1024)
        return {bucket: sum(values) / len(values) for bucket, values in totals.items() if values}

    downloads = speed_averages("sensor.cbr750_gateway_download_speed")
    uploads = speed_averages("sensor.cbr750_gateway_upload_speed")

    # Walk each tracker's timeline once, marking the buckets it spent at home. A tracker that never
    # changes state inside the window still counts, because its first row carries the state it
    # already held when the window opened.
    home_per_bucket: dict[int, int] = {bucket: 0 for bucket in buckets}
    for entity_id in tracker_ids:
        points = sorted(
            (point for point in (_parse_history_point(row) for row in by_entity.get(entity_id, [])) if point),
            key=lambda item: item[0],
        )
        if not points:
            continue
        cursor = 0
        state = points[0][1]
        for bucket in buckets:
            while cursor < len(points) and points[cursor][0] <= bucket + 3600:
                state = points[cursor][1]
                cursor += 1
            if state == "home":
                home_per_bucket[bucket] += 1

    points_out = [
        {
            "time": datetime.fromtimestamp(bucket, timezone.utc).isoformat().replace("+00:00", "Z"),
            "downloadMbps": round(downloads[bucket], 2) if bucket in downloads else None,
            "uploadMbps": round(uploads[bucket], 2) if bucket in uploads else None,
            "devices": home_per_bucket.get(bucket, 0),
        }
        for bucket in buckets
    ]

    download_values = [value for value in downloads.values()]
    upload_values = [value for value in uploads.values()]
    device_values = [home_per_bucket[bucket] for bucket in buckets]

    def summarize(values: list[float]) -> dict[str, float | None]:
        if not values:
            return {"average": None, "min": None, "max": None}
        return {
            "average": round(sum(values) / len(values), 2),
            "min": round(min(values), 2),
            "max": round(max(values), 2),
        }

    # Outages, merged across every signal that saw one. Built from the same
    # history payload already fetched above, so this costs no extra round trip.
    spans: list[dict[str, Any]] = []
    for entity_id in wan_ids:
        spans += connectivity.outages_from_binary(by_entity.get(entity_id, []), now, "wan")
    for entity_id in speed_ids:
        spans += connectivity.outages_from_gaps(by_entity.get(entity_id, []), now, "throughput")
    ip_events = connectivity.ip_changes(by_entity.get("sensor.cbr750_gateway_external_ip", []))

    reference = by_entity.get(speed_ids[0], []) if speed_ids else []
    observed_start, _ = connectivity.data_coverage(reference, now - window * 3600, now)
    connectivity_summary = connectivity.summarize(
        connectivity.merge_spans(spans),
        window_start=now - window * 3600,
        now=now,
        ip_events=ip_events,
        resolution_seconds=connectivity.poll_interval(reference),
        observed_start=observed_start,
    )
    wan_state = next(
        (str(entity.get("state")) for entity in all_states if entity.get("entity_id") in wan_ids),
        None,
    )
    connectivity_summary["wanState"] = wan_state
    connectivity_summary["externalIp"] = next(
        (str(entity.get("state")) for entity in all_states if entity.get("entity_id") in ip_ids),
        None,
    )

    return {
        "hours": window,
        "points": points_out,
        "download": summarize(download_values),
        "upload": summarize(upload_values),
        "devices": {
            **summarize([float(value) for value in device_values]),
            "now": sum(1 for entity in all_states if str(entity.get("entity_id", "")).startswith("device_tracker.") and entity.get("state") == "home"),
            "tracked": len(tracker_ids),
        },
        "connectivity": connectivity_summary,
    }


# When Home Assistant restarts, every device_tracker re-reports at the same
# instant. That is not 40 devices joining the network -- it is one restart, and
# showing it as activity buries the real joins and leaves entirely.
RESTART_BURST_MIN = 8


def _drop_restart_bursts(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for event in events:
        stamp = str(event["at"])[:19]
        counts[stamp] = counts.get(stamp, 0) + 1
    return [event for event in events if counts[str(event["at"])[:19]] < RESTART_BURST_MIN]


@app.get("/api/insights/health", dependencies=[Depends(require_configuration)])
async def home_health_insights(
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    """Everything that wants a human, plus the entity-registry cleanup list.

    Reads only current entity state -- no history -- so it stays cheap enough to
    poll from a wall panel.
    """
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    summary = home_health.health_summary(all_states)
    # What the "Turn off what's left on" button would switch off right now.
    summary["leftOn"] = [entity_id for _, _, entity_id in house_watch.switch_off_targets(all_states)]
    return summary


@app.get("/api/insights/watch", dependencies=[Depends(require_configuration)])
async def house_watch_insights(
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    """Things left on or open too long, the limits in use, and recent automatic switch-offs."""
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    return {
        "thresholds": house_watch.thresholds(),
        "exemptLightTerms": list(house_watch.EXEMPT_LIGHT_TERMS),
        "excludedLightIds": sorted(house_watch.current_settings().light_excluded_ids),
        "findings": [item.as_dict() for item in house_watch.findings(all_states)],
        "recentActions": house_watcher.recent,
    }


def home_location(states: list[dict[str, Any]]) -> tuple[float, float] | None:
    """The house's coordinates: `zone.home`, or failing that the weather entity's."""
    candidates = [entity for entity in states if entity.get("entity_id") == "zone.home"]
    candidates += [entity for entity in states if str(entity.get("entity_id", "")).startswith("weather.")]
    for entity in candidates:
        attributes = entity.get("attributes") or {}
        latitude, longitude = attributes.get("latitude"), attributes.get("longitude")
        if isinstance(latitude, (int, float)) and isinstance(longitude, (int, float)):
            return float(latitude), float(longitude)
    return None


@app.get("/api/insights/morning", dependencies=[Depends(require_configuration)])
async def morning_brief(
    units: str = "imperial",
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    """The morning brief: today's weather and what to do about it, the days ahead, and what house
    watch saw overnight. The forecast is optional -- without it the house half still answers."""
    imperial = units.lower() != "metric"
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error

    summary: dict[str, Any] | None = None
    garden_items: list[dict[str, Any]] = []
    advice: list[dict[str, Any]] = []
    days: list[dict[str, Any]] = []
    forecast_error: str | None = None
    location = home_location(all_states)
    if location is None:
        forecast_error = "Home Assistant has no home location"
    else:
        try:
            forecast = await weather_advice.fetch_forecast(get_http_client(), *location)
            summary = weather_advice.today_summary(forecast, imperial)
            advice = [item.as_dict() for item in weather_advice.build_advice(forecast, imperial)]
            days = weather_advice.week_ahead(forecast, imperial)
            garden_items = [item.as_dict() for item in garden.garden_advice(all_states, forecast, imperial)]
        except (httpx.HTTPError, ValueError) as error:
            forecast_error = f"Forecast unavailable: {error}"

    air_snap = air_quality.snapshot(all_states)
    return {
        "today": summary,
        "advice": advice,
        "days": days,
        "forecastError": forecast_error,
        "findings": [item.as_dict() for item in house_watch.findings(all_states)],
        "journal": house_watcher.journal_entries(),
        "recentActions": house_watcher.recent,
        "leftOn": [entity_id for _, _, entity_id in house_watch.switch_off_targets(all_states)],
        "garden": garden_items,
        "weekly": weekly.weekly_report(house_watcher.report_journal(), house_watcher.actions, time.time()),
        "bins": await bins_status_now(client),
        "replaceNow": maintenance.replace_now(all_states, salt_log.forecast()),
        "run": await run_status_now(all_states),
        "routine": await _safe(routine_report_now(client, all_states)),
        "air": [item.as_dict() for item in air_quality.air_advice(air_snap)],
        "airSnapshot": air_snap,
        "backup": home_health.backup_status(all_states),
    }


ROUTINE_TTL_S = 30 * 60.0


def _history_points(series: list[list[dict[str, Any]]]) -> list[tuple[float, str]]:
    return [point for row in (series[0] if series else []) if (point := connectivity.parse_point(row))]


async def routine_report_now(client: HomeAssistantClient | None = None, states: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """The patio-door routine and how today is going, learned from two weeks of the door's history."""
    ha = client or ha_client
    states = states if states is not None else await ha.states()
    candidates = [
        entity for entity in states
        if str(entity.get("entity_id", "")).startswith("binary_sensor.")
        and (entity.get("attributes") or {}).get("device_class") in ("door", "opening")
        and "patio" in f"{entity.get('entity_id', '')} {(entity.get('attributes') or {}).get('friendly_name', '')}".lower()
    ]
    # A re-paired sensor leaves a dead twin behind; read the one that is actually reporting.
    live = [entity for entity in candidates if entity.get("state") not in ("unavailable", "unknown")]
    door = max(live, key=lambda entity: str(entity.get("last_changed") or ""), default=None)
    if door is None:
        return None
    door_id = str(door["entity_id"])

    async def load() -> list[tuple[float, str]]:
        return _history_points(await ha.history(door_id, routines.WINDOW_DAYS * 24))

    points = await slow_cache.cached(f"routine:{door_id}", ROUTINE_TTL_S, load)
    zone = await local_time.home_zone(ha.config)
    report = routines.routine_report(points, zone, time.time())
    label = routines.clean_label((door.get("attributes") or {}).get("friendly_name") or door_id)
    return {"entityId": door_id, "label": label, **report}


async def bins_status_now(client: HomeAssistantClient) -> dict[str, Any]:
    zone = await local_time.home_zone(client.config)
    return bins.status(datetime.now(zone), bins.schedule_from_overrides(load_overrides()), bins.load_done_for())


@app.get("/api/reminders", dependencies=[Depends(require_configuration)])
async def reminders(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Bin night: the next pickup and whether a reminder is due right now, in the house's own time."""
    return {"bins": await bins_status_now(client)}


class BinsDoneRequest(BaseModel):
    # The pickup being acknowledged; null takes the acknowledgement back.
    pickupDate: date | None


@app.post("/api/reminders/bins/done", dependencies=[Depends(require_configuration)])
async def bins_done(request: BinsDoneRequest, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """"Bins are out": silences that pickup's reminders on the dashboard and on phones."""
    bins.save_done_for(request.pickupDate)
    return {"bins": await bins_status_now(client)}


@app.get("/api/morning-run", dependencies=[Depends(require_configuration)])
async def morning_run_status(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    return await run_status_now(states)


class SecureHouseRequest(BaseModel):
    confirm: bool = False


@app.post("/api/actions/secure-house", dependencies=[Depends(require_configuration), Depends(panel_lock.require_unlock("routines"))])
async def secure_house(request: SecureHouseRequest, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Locks the house doors and switches off lights and media that were left on. Worked out again
    here from live state, so a stale screen can only ever secure what is still left."""
    if not request.confirm:
        raise HTTPException(400, "Securing the house requires explicit confirmation")
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    _, actions = morning_run.left_behind(states)
    grouped: dict[tuple[str, str], list[str]] = {}
    for domain, service, entity_id in actions:
        grouped.setdefault((domain, service), []).append(entity_id)
    done: list[str] = []
    failures: list[dict[str, str]] = []
    for (domain, service), entity_ids in grouped.items():
        await run_group(client, domain, service, entity_ids, done, failures)
    return {"status": "partial" if failures else "completed", "secured": done, "failures": failures}


class ShoppingItemRequest(BaseModel):
    item: str


@app.post("/api/actions/shopping-list", dependencies=[Depends(require_configuration)])
async def add_to_shopping_list(request: ShoppingItemRequest, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Adds one item to the household's shopping list -- the only to-do action the panel can take."""
    item = request.item.strip()[:120]
    if not item:
        raise HTTPException(400, "Nothing to add")
    try:
        states = await client.states()
        todo = [entity for entity in states if str(entity.get("entity_id", "")).startswith("todo.")]
        target = next((entity for entity in todo if "shopping" in str(entity.get("entity_id"))), todo[0] if todo else None)
        if target is None:
            raise HTTPException(404, "Home Assistant has no to-do list to add to")
        await client.call_service("todo", "add_item", {"entity_id": target["entity_id"], "item": item})
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    return {"status": "added", "list": target["entity_id"], "item": item}


@app.get("/api/insights/weekly", dependencies=[Depends(require_configuration)])
async def weekly_insights() -> dict[str, Any]:
    return weekly.weekly_report(house_watcher.report_journal(), house_watcher.actions, time.time())


@app.get("/api/notifications/targets", dependencies=[Depends(require_configuration)])
async def notification_targets(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Home Assistant's notify services, phones first, for the Reminders settings tab."""
    try:
        services = await client.services()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    names = [
        f"notify.{name}"
        for domain in services if isinstance(domain, dict) and domain.get("domain") == "notify"
        for name in (domain.get("services") or {})
        if name not in ("send_message", "persistent_notification")
    ]
    names.sort(key=lambda name: (not name.startswith("notify.mobile_app_"), name))
    return {"targets": names}


class TestNotificationRequest(BaseModel):
    targets: list[str] | None = None


@app.post("/api/notifications/test", dependencies=[Depends(require_configuration)])
async def test_notification(request: TestNotificationRequest) -> dict[str, Any]:
    chosen = request.targets if request.targets is not None else list(notifier.settings_from_overrides(load_overrides()).targets)
    targets = tuple(target for target in chosen if re.match(r"^notify\.[a-z0-9_]+$", target))
    if not targets:
        raise HTTPException(400, "Choose at least one phone to notify")
    delivered = await phone_notifier.send(
        notifier.Message("test", "Home Panel", "Notifications are working. You will hear about bin night, the weather and the house here.", tag="home-panel-test"),
        targets,
    )
    if not delivered:
        raise HTTPException(502, "Home Assistant could not deliver the test notification")
    return {"status": "sent", "targets": list(targets)}


async def _safe(awaitable: Any) -> Any:
    """Optional extras (history reads) must never take down the page they decorate."""
    try:
        return await awaitable
    except (httpx.HTTPError, ValueError, KeyError, ConnectionError, RuntimeError, asyncio.TimeoutError):
        return None


async def _optional(awaitable: Any) -> Any:
    """Like `_safe`, for an endpoint function that reports trouble as an HTTPException."""
    try:
        return await _safe(awaitable)
    except HTTPException:
        return None


async def garage_health_now(client: HomeAssistantClient, cover_id: str, states: list[dict[str, Any]]) -> dict[str, Any]:
    async def load() -> dict[str, Any]:
        rows = await client.history(cover_id, 14 * 24)
        health = garage_health.opener_health(rows[0] if rows else [], time.time())
        tracker = next((entity for entity in states if str(entity.get("entity_id", "")).startswith("device_tracker.ratgdov")), None)
        health["wifiDropouts"] = None
        if tracker is not None:
            series = await client.history(str(tracker["entity_id"]), 7 * 24)
            health["wifiDropouts"] = len(flaky.dropout_times(series[0] if series else [], True))
        return health

    return await slow_cache.cached(f"garage:{cover_id}", ROUTINE_TTL_S, load)


@app.get("/api/insights/dropouts", dependencies=[Depends(require_configuration)])
async def device_dropouts(days: int = 7, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Devices that keep dropping off the network or going unavailable, over the last week."""
    window = max(1, min(days, 14))
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    ids = [str(entity["entity_id"]) for entity in states if flaky.watched(entity)]

    async def load() -> list[dict[str, Any]]:
        series: list[list[dict[str, Any]]] = []
        # Home Assistant refuses very long request lines, so a few hundred entity ids go in batches.
        for start in range(0, len(ids), 40):
            series += await client.history_many(ids[start:start + 40], window * 24)
        zone = await local_time.home_zone(client.config)
        return flaky.flaky_devices(series, {str(entity["entity_id"]): entity for entity in states}, zone, time.time(), window)

    try:
        devices = await slow_cache.cached(f"dropouts:{window}", ROUTINE_TTL_S, load)
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    return {"days": window, "watched": len(ids), "devices": devices[:12]}


HABITS_TTL_S = 5 * 60.0


@app.get("/api/insights/habits", dependencies=[Depends(require_configuration)])
async def house_habits(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Fridge door openings, the pantry light, and the thermostat switching between heat and cool."""
    ids = [habits.FRIDGE_DOOR, habits.PANTRY_LIGHT, habits.THERMOSTAT]

    async def load() -> dict[str, Any]:
        states = {str(entity["entity_id"]): entity for entity in await client.states()}
        present = [entity_id for entity_id in ids if entity_id in states]
        series = await client.history_many(present, (habits.DAYS + 1) * 24) if present else []
        points = _points_by_entity(series, present)
        zone = await local_time.home_zone(client.config)
        now = time.time()
        today = datetime.fromtimestamp(now, zone).date()
        rule = next((item for item in rule_engine.rules if item.get("template") == "pantry-light"), None)
        thermostat = states.get(habits.THERMOSTAT)
        return {
            "fridge": habits.openings(points[habits.FRIDGE_DOOR], zone, today) if habits.FRIDGE_DOOR in states else None,
            "pantry": {
                **habits.light_sessions(points[habits.PANTRY_LIGHT], zone, now, today),
                "rule": None if rule is None else {"id": rule["id"], "enabled": bool(rule.get("enabled"))},
            } if habits.PANTRY_LIGHT in states else None,
            "thermostat": {
                **habits.flips(points[habits.THERMOSTAT], zone, today),
                "entityId": habits.THERMOSTAT,
                "mode": thermostat.get("state"),
            } if thermostat else None,
        }

    try:
        return await slow_cache.cached("habits", HABITS_TTL_S, load)
    except httpx.HTTPError as error:
        raise upstream_error(error) from error


@app.get("/api/insights/batteries", dependencies=[Depends(require_configuration)])
async def low_batteries(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Battery sensors at or under 30%, lowest first, with when each was last marked replaced."""
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    return {"batteries": habits.batteries(states, battery_log.load()), "low": habits.BATTERY_LOW}


@app.post("/api/batteries/{entity_id}/replaced")
async def battery_replaced(entity_id: str, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Marks a battery replaced today (it drops off the list once the sensor reports the new level)."""
    if not entity_id.startswith("sensor.") or len(entity_id) > 255:
        raise HTTPException(422, "Not a battery sensor")
    zone = await local_time.home_zone(client.config)
    battery_log.mark(entity_id, datetime.now(zone).date())
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    return {"batteries": habits.batteries(states, battery_log.load()), "low": habits.BATTERY_LOW}


def _points_by_entity(series: list[list[dict[str, Any]]], ids: list[str]) -> dict[str, list[tuple[float, str]]]:
    """History rows keyed by entity id. Home Assistant names the entity only on each series'
    first row, and leaves out entities it has no history for, so position alone is not enough."""
    result: dict[str, list[tuple[float, str]]] = {entity_id: [] for entity_id in ids}
    for rows in series:
        entity_id = next((row.get("entity_id") for row in rows if row.get("entity_id")), None)
        if entity_id in result:
            result[entity_id] = [point for row in rows if (point := connectivity.parse_point(row))]
    return result


@app.get("/api/insights/rooms", dependencies=[Depends(require_configuration)])
async def room_balance_insight(days: int = 7, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Which rooms run warmer or cooler than the thermostat, and at what time of day."""
    window = max(1, min(days, 14))
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    rooms, reference = room_balance.room_sensors(states)
    ids = [str(entity["entity_id"]) for entity in rooms] + ([str(reference["entity_id"])] if reference else [])
    if len(rooms) < 2:
        return {"days": window, "unit": None, "reference": None, "spread": None, "rooms": []}
    unit = str(((reference or rooms[0]).get("attributes") or {}).get("unit_of_measurement") or "°F")
    climate = next((entity for entity in states if str(entity.get("entity_id", "")).startswith("climate.")), None)
    mode = str(climate.get("state")) if climate else None

    async def load() -> dict[str, list[tuple[float, str]]]:
        return _points_by_entity(await client.history_many(ids, window * 24), ids)

    try:
        series = await slow_cache.cached(f"rooms:{window}:{','.join(ids)}", ROUTINE_TTL_S, load)
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    zone = await local_time.home_zone(client.config)
    by_id = {str(entity["entity_id"]): entity for entity in states}
    return room_balance.room_balance(
        series, by_id, str(reference["entity_id"]) if reference else None, zone, time.time(), window, unit,
        mode if mode in ("cool", "heat") else None,
    )


CAR_ROLES = {
    "battery": "_battery",
    "connection": "_charging_connection_status",
    "odometer": "_odometer",
    "fuel": "_fuel_amount",
    "range": "_distance_to_empty_battery",
}


def car_sensors(states: list[dict[str, Any]]) -> tuple[dict[str, str], float | None]:
    """The car's sensors by role, and its battery capacity in kWh."""
    cars = [entity for entity in states if str(entity.get("entity_id", "")).startswith("sensor.") and house_watch._is_car(entity)]
    roles: dict[str, str] = {}
    capacity: float | None = None
    for entity in cars:
        entity_id = str(entity["entity_id"])
        if entity_id.endswith("_battery_capacity"):
            try:
                capacity = float(entity.get("state"))
            except (TypeError, ValueError):
                pass
            continue
        for role, suffix in CAR_ROLES.items():
            if entity_id.endswith(suffix) and role not in roles:
                roles[role] = entity_id
    return roles, capacity


async def car_summary_now(client: HomeAssistantClient, states: list[dict[str, Any]], window: int = 7) -> dict[str, Any] | None:
    """The car's charging week (see car_energy), or None when there is no plug-in car."""
    roles, capacity = car_sensors(states)
    if "battery" not in roles or "connection" not in roles:
        return None
    ids = list(roles.values())

    async def load() -> dict[str, list[tuple[float, str]]]:
        return _points_by_entity(await client.history_many(ids, window * 24), ids)

    series = await slow_cache.cached(f"car:{window}", ROUTINE_TTL_S, load)
    rate = load_overrides().get("energyRatePerKwh")
    zone = await local_time.home_zone(client.config)
    return car_energy.car_week(
        {role: series.get(entity_id, []) for role, entity_id in roles.items()}, capacity,
        float(rate) if isinstance(rate, (int, float)) else default_energy_rate(), zone, time.time(),
    )


@app.get("/api/insights/car", dependencies=[Depends(require_configuration)])
async def car_insight(days: int = 7, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Charging sessions, their cost at the household's rate, and how much driving was electric."""
    window = max(1, min(days, 14))
    try:
        states = await client.states()
        summary = await car_summary_now(client, states, window)
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    return {"available": False} if summary is None else {"available": True, **summary}


def _number(entity: dict[str, Any] | None) -> float | None:
    try:
        return float((entity or {}).get("state"))
    except (TypeError, ValueError):
        return None


@app.get("/api/car/departure", dependencies=[Depends(require_configuration)])
async def car_departure(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """When the car usually leaves, its charge by then, and whether to warm or cool it first."""
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    roles, _ = car_sensors(states)
    if "battery" not in roles:
        return {"available": False}
    by_id = {str(entity["entity_id"]): entity for entity in states}
    prefix = roles["battery"].removesuffix("_battery")
    garage = next(
        (entity for entity in states if str(entity.get("entity_id", "")).startswith("cover.")
         and ((entity.get("attributes") or {}).get("device_class") == "garage" or house_watch._mentions(entity, house_watch.GARAGE_TERMS))),
        None,
    )
    zone = await local_time.home_zone(client.config)

    async def mornings() -> dict[str, int]:
        if garage is not None:
            rows = await client.history(str(garage["entity_id"]), 14 * 24)
            found = departure.morning_departures(_history_points(rows), zone, ("opening", "open"))
            if found:
                return found
        use_id = f"{prefix}_car_connection"
        rows = await client.history(use_id, 14 * 24) if use_id in by_id else [[]]
        return departure.morning_departures(_history_points(rows), zone, ("car_in_use",))

    try:
        found = await slow_cache.cached("departures", ROUTINE_TTL_S, mornings)
        week = await _safe(car_summary_now(client, states))
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    forecast = None
    location = home_location(states)
    if location is not None:
        forecast = await _safe(weather_advice.fetch_forecast(get_http_client(), *location))
    plugged, _ = house_watch.car_charging_state(states)
    charging = str((by_id.get(f"{prefix}_charging_status") or {}).get("state", "")).lower() == "charging"
    climate_start = f"button.{prefix.split('.', 1)[1]}_start_climatization"
    plan = departure.departure_plan(
        found=found,
        now=datetime.now(zone),
        level=_number(by_id.get(roles["battery"])),
        target=_number(by_id.get(f"{prefix}_target_battery_charge_level")) or 100.0,
        plugged=bool(plugged),
        charging=charging,
        minutes_to_full=_number(by_id.get(f"{prefix}_estimated_charging_time")),
        pct_per_hour=(week or {}).get("pctPerHour"),
        miles_per_pct=(week or {}).get("milesPerPct"),
        forecast=forecast,
    )
    feels = (plan.get("departure") or {}).get("feelsLikeC")
    imperial = await local_time.home_is_imperial(client.config)
    if plan.get("departure") is not None:
        plan["departure"]["feelsLike"] = (round(feels * 9 / 5 + 32) if imperial else round(feels)) if feels is not None else None
        plan["departure"]["temperatureUnit"] = "°F" if imperial else "°C"
    return {
        "available": True,
        "source": "garage" if garage is not None else "car",
        "climateButton": climate_start if climate_start in by_id else None,
        **plan,
    }


async def fetch_statistics(statistic_ids: list[str], days: int) -> dict[str, list[dict[str, Any]]]:
    """Daily long-term statistics over the WebSocket API: months of history the recorder has
    already summarised, where the plain history API keeps only about ten days."""
    start = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    result = await bridge.send_command(
        "recorder/statistics_during_period",
        start_time=start, statistic_ids=statistic_ids, period="day", types=["change", "mean"],
    )
    return result if isinstance(result, dict) else {}


_STATISTIC_ID = re.compile(r"^[a-z0-9_]+[.:][a-z0-9_]+$")


@app.get("/api/statistics", dependencies=[Depends(require_configuration)])
async def statistics(ids: str, days: int = 30) -> dict[str, list[dict[str, Any]]]:
    """Read-only daily long-term statistics (mean and change) for up to 50 sensors, up to a year back."""
    wanted = [item for item in dict.fromkeys(part.strip() for part in ids.split(",")) if item]
    if not wanted or len(wanted) > 50 or not all(_STATISTIC_ID.match(item) for item in wanted):
        raise HTTPException(422, "ids must be 1-50 comma-separated sensor ids")
    try:
        return await fetch_statistics(wanted, max(1, min(days, 365)))
    except (ConnectionError, RuntimeError, asyncio.TimeoutError) as error:
        raise HTTPException(502, f"Home Assistant statistics request failed: {error}") from error


@app.get("/api/insights/fridge", dependencies=[Depends(require_configuration)])
async def fridge_insight(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Whether the fridge is using more electricity than it used to."""
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    meters = [
        entity for entity in states
        if str(entity.get("entity_id", "")).startswith("sensor.")
        and (entity.get("attributes") or {}).get("device_class") == "energy"
        and house_watch._mentions(entity, ("fridge", "refrigerator"))
    ]
    if not meters:
        return {"available": False}
    ids = [str(entity["entity_id"]) for entity in meters]

    async def load() -> dict[str, list[dict[str, Any]]]:
        return await fetch_statistics(ids, fridge_trend.RECENT_DAYS + fridge_trend.BASELINE_DAYS + 2)

    try:
        stats = await slow_cache.cached("fridge-stats", 3 * 3600.0, load)
    except (ConnectionError, RuntimeError, asyncio.TimeoutError) as error:
        raise HTTPException(502, f"Home Assistant statistics unavailable: {error}") from error
    zone = await local_time.home_zone(client.config)
    best: tuple[str, dict[Any, float]] | None = None
    for entity in meters:
        unit = str((entity.get("attributes") or {}).get("unit_of_measurement") or "kWh")
        days = fridge_trend.daily_use(stats.get(str(entity["entity_id"]), []), zone, 0.001 if unit == "Wh" else 1.0)
        if best is None or len(days) > len(best[1]):
            best = (str(entity["entity_id"]), days)
    rate = load_overrides().get("energyRatePerKwh")
    assert best is not None
    report = fridge_trend.fridge_trend(
        best[1], datetime.now(zone).date(), float(rate) if isinstance(rate, (int, float)) else default_energy_rate(), states,
    )
    return {"available": True, "entityId": best[0], **report}


def _outdoor_statistic(states: list[dict[str, Any]]) -> tuple[str, str] | None:
    """(entity id, unit) of the outdoor temperature sensor whose daily mean the HVAC log stores."""
    for entity in states:
        attributes = entity.get("attributes") or {}
        if (
            str(entity.get("entity_id", "")).startswith("sensor.") and attributes.get("device_class") == "temperature"
            and house_watch._mentions(entity, house_watch.OUTDOOR_TERMS)
        ):
            return str(entity["entity_id"]), str(attributes.get("unit_of_measurement") or "°F")
    return None


@app.get("/api/insights/hvac", dependencies=[Depends(require_configuration)])
async def hvac_insight(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Daily heating/cooling runtime, how it compares with similar weather, and the filter."""
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    climate = next((entity for entity in states if str(entity.get("entity_id", "")).startswith("climate.")), None)
    if climate is None:
        return {"available": False}
    climate_id = str(climate["entity_id"])
    zone = await local_time.home_zone(client.config)

    async def load() -> tuple[dict[str, dict[str, float]], dict[str, float]]:
        rows = await client.history_with_attributes(climate_id, 10 * 24)
        points = [
            (stamp, str((row.get("attributes") or {}).get("hvac_action") or "idle"))
            for row in (rows[0] if rows else [])
            if (stamp := house_watch._parse_time(row.get("last_changed"))) is not None
        ]
        runtime = hvac_runtime.daily_runtime(points, zone, time.time())
        outdoor: dict[str, float] = {}
        source = _outdoor_statistic(states)
        if source is not None:
            stats = await _safe(fetch_statistics([source[0]], 12)) or {}
            for row in stats.get(source[0], []):
                if isinstance(row.get("mean"), (int, float)) and isinstance(row.get("start"), (int, float)):
                    day = datetime.fromtimestamp(row["start"] / 1000, zone).date().isoformat()
                    outdoor[day] = row["mean"] if source[1] in ("°F", "F") else row["mean"] * 9 / 5 + 32
        return runtime, outdoor

    try:
        runtime, outdoor = await slow_cache.cached(f"hvac:{climate_id}", ROUTINE_TTL_S, load)
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    today = datetime.now(zone).date()
    if hvac_log.merge(runtime, outdoor, today):
        hvac_log.save()
    report = hvac_runtime.hvac_report(hvac_log, runtime.get(today.isoformat()), today)
    return {"available": True, "entityId": climate_id, "action": (climate.get("attributes") or {}).get("hvac_action"), **report}


class FilterChangedRequest(BaseModel):
    # The day the filter was changed; null forgets it.
    changedOn: date | None


@app.post("/api/maintenance/hvac-filter", dependencies=[Depends(require_configuration)])
async def hvac_filter_changed(request: FilterChangedRequest, client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    zone = await local_time.home_zone(client.config)
    today = datetime.now(zone).date()
    if request.changedOn is not None and request.changedOn > today:
        raise HTTPException(400, "The filter cannot have been changed in the future")
    hvac_log.filter_changed = request.changedOn.isoformat() if request.changedOn else None
    hvac_log.save()
    return {"filter": hvac_runtime.filter_status(hvac_log, today)}


@app.get("/api/insights/maintenance", dependencies=[Depends(require_configuration)])
async def maintenance_insights(
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    """Consumable wear, reservoir levels, mechanical drift and device faults."""
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    forecast = salt_log.forecast()
    summary = maintenance.maintenance_summary(all_states)
    if summary.get("garage"):
        summary["garage"]["health"] = await _safe(garage_health_now(client, summary["garage"]["entityId"], all_states))
    return {
        **summary,
        "saltForecast": forecast,
        "replaceNow": maintenance.replace_now(all_states, forecast),
    }


@app.get("/api/network/mesh", dependencies=[Depends(require_configuration)])
async def whole_network(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Every device and the hub or router it talks through (see network_mesh)."""
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    registry: dict[str, Any] = {"entities": {}, "areas": {}}
    # Without the registry there is still the router's own list.
    with contextlib.suppress(ConnectionError, RuntimeError, asyncio.TimeoutError):
        registry = await registry_snapshot.get()
    return network_mesh.build(states, registry["entities"], registry_snapshot.devices, registry_snapshot.platforms, registry["areas"])


@app.get("/api/insights/clients", dependencies=[Depends(require_configuration)])
async def network_clients(
    hours: int = 24,
    client: HomeAssistantClient = Depends(get_client),
) -> dict[str, Any]:
    """What is on the network now, and what joined or left recently.

    The router publishes one `device_tracker` per client carrying its IP, MAC
    and hostname, so the current list comes straight from entity state. The
    join/leave timeline needs history, which is a second (larger) request --
    hence a separate endpoint from /insights/network rather than making that
    one slower for callers that only want speeds.
    """
    window = max(1, min(hours, 168))
    try:
        all_states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error

    trackers = [
        entity for entity in all_states
        if str(entity.get("entity_id", "")).startswith("device_tracker.")
    ]

    def describe(entity: dict[str, Any]) -> dict[str, Any]:
        attributes = entity.get("attributes") or {}
        return {
            "entityId": entity.get("entity_id"),
            "name": attributes.get("friendly_name") or entity.get("entity_id"),
            "ip": attributes.get("ip"),
            "mac": attributes.get("mac"),
            "hostname": attributes.get("host_name"),
            "home": entity.get("state") == "home",
            "since": entity.get("last_changed"),
        }

    described = [describe(entity) for entity in trackers]
    # Most recently changed first: a device that just joined is the one someone
    # is most likely looking for.
    described.sort(key=lambda item: str(item["since"] or ""), reverse=True)

    events: list[dict[str, Any]] = []
    tracker_ids = [str(entity["entity_id"]) for entity in trackers]
    if tracker_ids:
        try:
            series = await client.history_many(tracker_ids, window)
        except httpx.HTTPError as error:
            raise upstream_error(error) from error
        names = {item["entityId"]: item["name"] for item in described}
        for rows in series:
            if not rows:
                continue
            entity_id = str(rows[0].get("entity_id", ""))
            previous: str | None = None
            for row in rows:
                parsed = connectivity.parse_point(row)
                if not parsed:
                    continue
                moment, state = parsed
                # Only transitions are interesting; the first row just carries
                # whatever state the device already held when the window opened.
                if previous is not None and state != previous and state in ("home", "not_home"):
                    events.append({
                        "at": datetime.fromtimestamp(moment, timezone.utc).isoformat().replace("+00:00", "Z"),
                        "name": names.get(entity_id, entity_id),
                        "joined": state == "home",
                    })
                previous = state
        events.sort(key=lambda item: str(item["at"]), reverse=True)
        events = _drop_restart_bursts(events)

    firmware = next(
        (entity for entity in all_states if entity.get("entity_id") == "update.cbr750_firmware"),
        None,
    )
    firmware_attributes = (firmware or {}).get("attributes") or {}

    return {
        "hours": window,
        "onlineCount": sum(1 for item in described if item["home"]),
        "trackedCount": len(described),
        "clients": [item for item in described if item["home"]],
        "events": events[:40],
        "router": {
            "firmwareInstalled": firmware_attributes.get("installed_version"),
            "firmwareLatest": firmware_attributes.get("latest_version"),
            "updateAvailable": (firmware or {}).get("state") == "on",
        },
    }


@app.get("/api/history/{entity_id}", dependencies=[Depends(require_configuration)])
async def history(
    entity_id: str,
    hours: int = 24,
    client: HomeAssistantClient = Depends(get_client),
) -> list[list[dict[str, Any]]]:
    try:
        return await client.history(entity_id, max(1, min(hours, 24 * 31)))
    except httpx.HTTPError as error:
        raise upstream_error(error) from error


def _outside_temperature(states: dict[str, dict[str, Any]], forecast: dict[str, Any] | None, imperial: bool) -> int | None:
    """The forecast model's temperature for this hour, else the weather entity's."""
    hourly = (forecast or {}).get("hourly") or {}
    here = weather_advice.local_now(forecast).strftime("%Y-%m-%dT%H:00") if forecast else ""
    if here in (hourly.get("time") or []):
        celsius = hourly["temperature_2m"][hourly["time"].index(here)]
        if isinstance(celsius, (int, float)):
            return round(celsius * 9 / 5 + 32 if imperial else celsius)
    weather = next((entity for key, entity in states.items() if key.startswith("weather.")), None)
    value = ((weather or {}).get("attributes") or {}).get("temperature")
    return round(value) if isinstance(value, (int, float)) else None


async def _daily_electricity(states: list[dict[str, Any]], zone: Any) -> list[float]:
    """kWh for the latest finished days the whole-home meter has reported, oldest first."""
    meter = ai_facts.whole_home_meter(states, load_overrides().get("wholeHomeEnergyEntity"))
    if meter is None:
        return []
    entity = next(item for item in states if item.get("entity_id") == meter)
    scale = 0.001 if (entity.get("attributes") or {}).get("unit_of_measurement") == "Wh" else 1.0
    stats = await slow_cache.cached(f"echo-energy:{meter}", 3600.0, lambda: fetch_statistics([meter], 16))
    today = datetime.now(zone).date()
    days = ai_facts.statistic_days(stats.get(meter, []), zone, {"counter": True, "scale": scale, "monthly": True})
    return [round(days[day], 1) for day in sorted(days) if day < today][-14:]


@app.get("/api/load")
async def computer_busy() -> dict[str, Any]:
    """Processor and memory of the machine(s) behind the panel (see host_load)."""
    host = await computer_load.computer(get_http_client())
    machines = [machine for machine in (host, computer_load.local()) if machine]
    if mode_keeper.state()["mode"] == "guest":
        machines = [machine | {"top": []} for machine in machines]
    return {"machines": machines}


@app.get("/api/echo-den", dependencies=[Depends(require_configuration)])
async def echo_den_display(client: HomeAssistantClient = Depends(get_client)) -> dict[str, Any]:
    """Everything the den's desk display shows, in one read-only answer (see echo_den)."""
    try:
        states = await client.states()
    except httpx.HTTPError as error:
        raise upstream_error(error) from error
    by_id = {str(entity["entity_id"]): entity for entity in states}
    zone = await local_time.home_zone(client.config)
    imperial = await local_time.home_is_imperial(client.config)
    now = datetime.now(zone)
    location = home_location(states)
    guest = mode_keeper.state()["mode"] == "guest"

    async def overhead() -> dict[str, Any] | None:
        found = await asyncio.wait_for(nearby_aircraft(*location, limit=1), timeout=8)
        return (found["aircraft"] or [None])[0]

    async def nothing() -> None:
        return None

    forecast, leave, habit, energy, aircraft, bin_day, silent, morning, washing, prep = await asyncio.gather(
        _safe(weather_advice.fetch_forecast(get_http_client(), *location)) if location else nothing(),
        # Guests see the clock, the weather and the sky, not the household's comings and goings.
        nothing() if guest else _optional(car_departure(client)),
        nothing() if guest else _optional(house_habits(client)),
        nothing() if guest else _safe(_daily_electricity(states, zone)),
        _safe(slow_cache.cached("echo-aircraft", 90.0, overhead)) if location else nothing(),
        _safe(bins_status_now(client)),
        nothing() if guest else _safe(home_checks.silent()),
        nothing() if guest else _safe(home_checks.morning()),
        nothing() if guest else _safe(home_checks.laundry()),
        nothing() if guest else _safe(home_checks.storm()),
    )
    days = weather_advice.week_ahead(forecast, imperial) if forecast else []
    queries, blocked = (echo_den.number(next((entity for key, entity in by_id.items() if key.endswith(suffix)), None)) for suffix in ("adguard_home_dns_queries", "adguard_home_dns_queries_blocked"))
    den = by_id.get(home_modes.settings_from_overrides(load_overrides()).pet_sensor)
    temperature = echo_den.number(den)
    today = weather_advice.today_summary(forecast, imperial) if forecast else None
    open_long = [] if guest else [item.as_dict() for item in house_watch.findings(states) if item.rule in ("open_after_dark", "garage_open", "lock_unlocked")]
    words = echo_den.build_cards(
        now, today=today, tomorrow=days[0] if days else None, leave=leave, fridge=(habit or {}).get("fridge"), energy=energy,
        ads=(queries, blocked) if queries is not None and blocked is not None and not guest else None, bins=bin_day,
        report=None if guest else reviewer.latest("week"), aircraft=aircraft, imperial=imperial,
    )
    scenes = [den_scenes.climate_card(by_id), den_scenes.media_card(by_id)] if guest else [
        *den_scenes.laundry_scenes(echo_den.laundry_cards(washing), washing), den_scenes.car_card(by_id, imperial), den_scenes.climate_card(by_id),
        den_scenes.vacuum_card(by_id), den_scenes.media_card(by_id), den_scenes.house_card(by_id, (silent or {}).get("items")), den_scenes.night_light_card(by_id),
    ]
    return {
        "timeZone": getattr(zone, "key", None),
        "night": mode_keeper.state()["mode"] == "night",
        "den": None if temperature is None else {"temperature": round(temperature), "unit": (den.get("attributes") or {}).get("unit_of_measurement") or "°"},
        "outside": {"temperature": _outside_temperature(by_id, forecast, imperial), "sky": echo_den.sky((today or {}).get("weatherCode"))},
        "alerts": echo_den.alerts(states, open_long, (silent or {}).get("items")),
        "cards": den_scenes.in_turn(echo_den.leaving_card(morning) + echo_den.storm_card(prep), den_scenes.with_pictures(scenes, pictures.listing()), words),
    }


@app.websocket("/api/ws")
async def events(websocket: WebSocket) -> None:
    await websocket.accept()
    queue = bridge.subscribe()
    try:
        await websocket.send_json({"type": "ready", "configured": settings.configured})
        while True:
            # Text frames, as before; orjson and the slimmed event make each one about a third the size.
            await websocket.send_text(fast.dumps(fast.slim_event(await queue.get())).decode())
    except WebSocketDisconnect:
        pass
    finally:
        bridge.unsubscribe(queue)


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    @app.get("/echo-den", include_in_schema=False)
    async def echo_den_page() -> FileResponse:
        """The den's Echo Show: a page of its own, a fraction of the size of the wall panel's."""
        return FileResponse(frontend_dist / "echo-den.html", headers={"cache-control": fast.REVALIDATE})

    @app.get("/echo-den/", include_in_schema=False)
    async def echo_den_slash() -> RedirectResponse:
        return RedirectResponse("../echo-den")  # its assets are relative, so the trailing slash would lose them

    app.mount("/", fast.PrecompressedStaticFiles(directory=frontend_dist, html=True), name="frontend")

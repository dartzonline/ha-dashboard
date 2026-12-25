# AGENTS.md: Home Panel 2.0 ("home OS")

This file is a handoff note for anyone, human or agent, who picks up work on the `home-os` branch. It records what has been built so far, what is still waiting, and the rules for working on this branch.

## What this repo is

Home Panel is a Home Assistant wall-tablet dashboard, shipped as an HA add-on.

| Part | Details |
| --- | --- |
| Frontend | `frontend/`: React 19, TypeScript, Vite (rolldown), vitest. Needs **Node 22**; after switching Node versions, run `npm ci`. |
| Backend | `backend/app/`: FastAPI, httpx, websockets. Talks to the HA REST and WebSocket APIs. Tests run with `pytest`. |
| Add-on | Described by `config.yaml` and `repository.yaml`. Served on port 8000 through ingress. |
| Stable panel | Runs on the tablet from `main`, at http://192.168.1.87:8000. HA itself is at 192.168.1.87:8123. |

## Branch and release plan

- `main` holds the stable releases. **2.0.0** was released from `home-os` on 2026-12-16 (see the release plan below); before that it was at 1.32.0.
- `home-os` holds the 2.0 work. It installs as a separate **preview add-on**, so it can run beside the stable panel:
  - name "Home Panel Preview"
  - slug `home_command_center_preview`
  - host port **8001**
- Each 2.0 feature ships as its own `2.0.0-alpha.N` commit, with a CHANGELOG entry and a version bump in `config.yaml`, and is pushed to `home-os`.
- **Do not push 2.0 work to `main`** until the owner says to release. At release time:
  - merge `home-os` into `main` as **2.0.0**;
  - restore main's add-on name, slug (`home_command_center`) and port (8000) in `config.yaml` and `repository.yaml`.

## Ground rules

- **The live panel controls real locks and the garage.** Tests, previews and screenshots may only send GET requests to the live panel. Never POST, PUT or DELETE to it unless the owner explicitly asks.
- **Rules may never unlock a door or open the garage.** The rules engine enforces this; keep it that way.
- **UI changes need the owner's approval of screenshots before they are committed.**
- **No page may scroll on the wall panel** (1280×800 and 1443×902, the Fire HD 10). Split a tall page into screens with `TabPager` (shell-kept slides via `TAB_SECTION_COUNTS` so rotation and the URL follow); device grids use `ui/PagedGrid`, long lists `ui/PagedList`. Measure with a read-only (GET-only) Vite preview and headless Chrome, with a notice banner showing.
- Keep personal data (names, emails, GPS coordinates, device and MAC addresses) out of commits, logs and outside requests. The repo is public; use made-up names in tests.
- Commit messages carry no AI co-author or "generated with" lines.
- Before each alpha commit, run these checks:
  - `cd backend && pytest`
  - `cd frontend && npx tsc -b && npx vitest run && npm run build && npx eslint .`
- eslint currently reports 27 problems, all pre-existing (including App.tsx `set-state-in-effect`). New code should not add to that count.

## Done on `main` (1.30.0 to 1.32.0)

- **Hatch page** (`HatchView`) and **`backend/app/hatch.py` (`HatchKeeper`)**: the Hatch was reflashed with ESPHome.
  - The night light stays **red at 20% from 19:00 to 07:00**.
  - The clock shows for **10 s every minute** from 19:00 to 07:00 and from 11:00 to 17:00, and is **off outside those windows**.
  - The house watch never turns the Hatch off.
- **Lawn Christmas lights** (`switch.smart_outdoor_plug_switch_1/2`) run from sunset to sunrise. This was first done in `sun_switches.py`; on `home-os` it is replaced by holiday lights.
- **New tiles:**
  - Hatch light and clock
  - Xmas lawn plugs 1 and 2
  - Porch light 1
  - Landscape lights
  - Fridge express
  - Christmas tree (`switch.living_room_livingroom_christmas_tree`)
- **Auto-discovery** (`discovery.py`, `useDiscovery.ts`, `DiscoveryPrompt`):
  - When a new device appears, the panel asks for approval and then adds a tile.
  - When a device has gone away, it asks whether to remove its tile (`StaleTilePrompt`).
  - State is kept in `discovery.json`.
- **`GET /api/statistics`** returns long-term statistics for pattern analysis.
- **Fix:** `event_bridge` now allows 64 MiB websocket messages. Before this, the registry reply was over 1 MiB, which dropped live updates.

## Done on `home-os` (2.0.0-alpha.1 to alpha.11, all pushed)

| Alpha | What it added |
| --- | --- |
| 1 to 3 | **Home modes** (`modes.py`, `ModeSheet`, mode chip): Home, Away, Night, Guest and Vacation.<br>• Automatic Night runs 22:30 to 06:30.<br>• Away needs every household phone to be away for 15 min and no indoor motion for 15 min.<br>• Guest and Vacation are manual only, and a mode picked by hand holds until the automatic choice changes.<br>• Phones can be listed as tracker ids, `mac:<addr>` or `name:<text>` (Orbi device names).<br>• **Dog care:** the dog is crated in the den when the house is empty. In Away mode the panel watches `sensor.office_temperature_temperature_2` and alerts below 62°F or above 80°F, or when the sensor goes silent. It does not watch in Vacation mode, because the dog is at the sitter. |
| 4 | **Inbox** (`inbox.py`, `Inbox.tsx`) and a **house log** that persists across restarts (`house_log.py`, `HouseLogView`). |
| 5 | **PIN** for important controls and a child lock (`panel_lock.py`, `PinPad`, `PinGate`, Settings → Security), plus a complete **Guest mode** with `GuestWelcome`. |
| 6 | • **Rules in plain words** (`rules.py`, `RulesView`, `RuleEditor`), starting from five templates.<br>• **Arrivals and departures** (`arrivals.py`).<br>• **Holiday lights** (`holiday_lights.py`, `HolidayLightsView`): schedules, season dates, skip tonight, and cost. The house watch leaves these lights alone.<br>• **System page** (`system_status.py`, `heartbeat.py`, `SystemView`). |
| 7 | • **Residence 2.0 UI** (`HomeLauncher.tsx`, `index.css`, `App.tsx`, restyled pages): warm stone/linen Day and warm charcoal/brass Evening, following the sun by default.<br>• **Full-width shell:** slide-over drawer from the top-left Menu button (plus 1-tap Home return), with optional persistent rail in Settings → Theme.<br>• **Year-round & cultural themes** (`seasons.ts`, `theme.ts`, `SeasonalEffects.tsx`): Winter, Spring, Summer, Fall, Ugadi, July 4th, India Independence, Halloween, Diwali, and Holidays, with per-season customization and high-contrast daytime tints.<br>• **Weather daylight sky & polish:** daylight sky treatments, Today 8-hour strip, portaled `RuleEditor`, and System/Flights/topbar fixes. |
| 8 | Closed known gaps:<br>• Rule and holiday-light writes need the PIN (`settings` area; run-now, skip and all-lights use `routines`).<br>• Rule waits are saved in `rules.json` and survive a restart (dropped if over 1 h late).<br>• The departure check stays quiet when an "everyone left" rule already alerted.<br>• `useDialog`: only the topmost dialog handles Escape/Tab.<br>• `DiscoveryPrompt` offers "Add to Holiday lights" for festive devices.<br>• Removed the unused `sun_switches` import from `main.py`. |
| 9 | **Speed:**<br>• `backend/app/fast.py`: slim states/events (no `context`, `last_reported`, full `old_state`), orjson, `PrecompressedStaticFiles` (br/gz twins; gzip only via ingress; `assets/` immutable, `index.html` no-cache).<br>• `GZipMiddleware` for API replies; `ORJSONResponse` default.<br>• `HomeAssistantClient.states()` shares one in-flight fetch and a 2 s snapshot, dropped on `call_service`. Never mutate the returned entity dicts.<br>• Frontend: more `React.lazy` (sheets, Weather, World, seasonal effects), idle prefetch, React in its own chunk, `scripts/compress.mjs` after `vite build`.<br>• **AdGuard page** (`AdGuardView`) in the Menu, guest-hidden. |
| 10 | **Parity with `main`:** `stable_import.py` + `POST /api/import/stable` (PIN `settings`, LAN-only source, GETs `/api/config` and `/api/wifi` on the stable panel) and `StableImport` card at the top of Settings on prerelease versions. Thermostat quick card restored on Home. Code-level audit found no other page, tab or card from `main` missing. Not copyable: the stable panel's HVAC run-time history (not exposed by its API). |
| 11 | Owner-chosen features and tweaks:<br>• `habits.py` + `GET /api/insights/habits` (fridge door opens, pantry light sessions + pantry-light rule state, thermostat heat↔cool flips; 5 min cache), `GET /api/insights/batteries`, `POST /api/batteries/{id}/replaced` (`battery-log.json`).<br>• `HabitsView` page (`habits` section, guest-hidden); `AttentionChips`, `QuickScenes`, `NowPlaying`, `RoomCards`/`RoomSheet` on Home (`HomeExtras.tsx`, helpers in `homeData.ts`).<br>• `NightClock` (helpers in `nightHours.ts`): 00:00 to 06:00, after 2 min idle; touches on the clock don't count as activity so the waking tap can't fall through. |

## Done on `main` after 2.0.0

- **2.0.1:** every page fits the screen. Home is split into Home / Controls / Devices; tile pages, System, Habits and Volvo get screens; long lists page; Morning, Maintenance, Roborock, Weather and Flights tightened.
- **2.0.2:** contrast pass. `themeTokens()` in `theme.ts` derives every palette's day and night tokens (day: linen panes, deeper canvas, firmer borders and muted text; night: panes and borders lifted off the canvas); `index.css` gives day panes a drawn edge and firmer shadow. `theme.test.ts` checks 4.5:1 text contrast and pane/canvas separation on the derived tokens, so tune colours there, not in the raw palettes alone.

- **2.1.0:** three additions and a redesign.
  - **House review** (`ai_facts.py`, `ai_review.py`, `ReviewView`, `ReviewTeaser`): weekly, monthly and on-demand reviews by Gemini (Interactions API, `store: false`). `Redactor` strips people, addresses and ids; never send entity ids, trackers or cameras. Observations must cite facts. `ai_quota.py` counts requests per model (reset midnight Pacific) and `ask_any` falls through `gemini_model` in order. Daily totals are kept in `ai-daily.json` because the recorder only holds about 10 days.
  - **Den display** (`echo_den.py`, `frontend/echo-den.html`, `src/echoDen/`): read-only page at `/echo-den`, its own Vite entry.
  - **Look:** petrol for navigation, amber only for "on" (see `docs/design-system.md`). Menu groups live in `navGroups.ts`.
  - `freshWeather.ts` swaps outdoor sensors frozen for over 3 h for the weather entity's values.

- **2.2.0:** `household.py` (router and `Household`) ties together:
  - `silence.py` (a silent device never counts as locked or closed), `bedtime.py`, `leaving.py`, `suggestions.py`, `comfort.py` and `wear.py`.
  - Frontend: `useHouseChecks.ts`, `HouseCheckCard`, `ComfortView`, `WearPanel`, `RuleSuggestions`.
  - `silence._SAME` pairs a "main" or "entry" door sensor with the front lock.

- **2.3.0:**
  - `laundry.py`: LG machines report `end` for 30 s and then `power_off`, so a finish is worked out from the last phase seen. State is kept in `laundry.json`.
  - `laundry_time.py`: past loads are grouped by the machine's opening estimate; seeded from ten days of recorder history.
  - `pictures.py` and `ui/DeviceStage`: one household picture per slot in `/data/pictures`, lit by state. To light another page, add its slot to `SLOTS`. Never commit the household's pictures; the owner asked for one exception, the car in `default_pictures`.
  - `storm.py`: checklist built on `weather_advice`; ticks and sent notes are kept in `storm-prep.json` for 36 h.
  - Frontend: `LaundrySheet`, `laundryWords.ts`, `StormPrepCard`; both are read by `useHouseChecks.ts`.

- **2.4.0:**
  - `ui/DeviceArt.tsx`: drawings (house, laundry, vacuum, Hatch, bins) that move with the real thing. The house is modelled on the owner's; never add its number or commit a photo of it.
  - `SectionStage.tsx` places them on Security, Climate and Appliances; `houseStage.ts` works out the light and the words. Inside doors and the car do not light the house.
  - `den_scenes.py` makes the den display's picture cards; its page spells out the drawings' colours in `echoDen.css` because the display's browser may lack `color-mix`. The house rules there mirror `houseStage.ts`: change both.
  - `/api/entity-picture/{id}` is the only way to show a media cover; Home Assistant's own path needs its token.

- **2.5.0:** `host_load.py` (`GET /api/load`) and `HostLoad.tsx`: processor and memory rings in the top bar. `/proc` describes Home Assistant's machine; the computer underneath needs Glances (`glances_url`) or the Homebridge UI (`homebridge_url` and a sign-in; it only signs in and reads status). Tiles of kind `toggle` whose entity is gone are not drawn.

- **2.6.0:** `downloadsModel.ts` and `DownloadsTab.tsx` (Network's fourth tab): `binary_sensor.surfshark_vpn` (a webhook sensor on the household's HA) and the qBittorrent integration.

- **2.7.0:** `PageStage.tsx` puts a picture down the left of most pages (`PICTURE_PAGES` in `App.tsx`; Lights and Scenes use the `has-stage` tile layout). Drawings are in `ui/PageArt.tsx`, what they show and say in `pageStories.ts`, layout overrides in `PageArt.css`. Each has a slot in `pictures.py`; every view of the house shares `house`, and must be the owner's house (`HouseArt`), never an invented one. Rules and System have no picture, by the owner's choice. Network's picture is its first tab, the map: `network_mesh.py` (`GET /api/network/mesh`, no addresses in the reply) works out each device's radio and hub from the device registry, `meshLayout.ts` places them, `NetworkMap.tsx` draws on a canvas. Home Assistant does not report mesh routes, so devices link to their hub; do not draw invented routes. The VPN Wi-Fi buttons on Downloads only set `input_select.vpn_wifi_profile`; the household's own automation runs the switch, and `shell_command` stays blocked from the panel.

- **2.7.1:** devices re-added to Home Assistant came back under new names. The softener's salt sensor is matched by the end of its id (`maintenance.salt_status`), as the Hatch already was; tile ids in `dashboardConfig.ts` still need changing by hand. `hatch.is_gadget_part` marks screens and status lamps that are lights to Home Assistant only: anything that switches lights off must skip them (`house_watch.is_exempt_light` does), and `longRunningLights.ts` mirrors it.

## Still to do (known gaps and follow-ups)

- **Not yet verified on the Fire tablet's WebView:** fonts, motion and `:has()`.

- Checks that use the registry have not been tested against the live HA.
- **Presence setup (owner action):**
  - Give each iPhone a clear name.
  - Set Private Wi-Fi Address to Off or Fixed on the home network.
  - Install the HA app on every household phone with location set to "Always".
  - Choose the household phones in the mode sheet; none are built in, and with none Away never starts by itself.
- **Data history:** the recorder keeps only about 10 days. Add `recorder: purge_keep_days: 90` to HA so that 1–2 month pattern analysis becomes possible.
- **Feature ideas from the data** (suggest these to the owner before building):
  - The fridge door opens about 36 times a day.
  - The pantry light is often left on.
  - The thermostat flips between heat and cool.
  - The media room runs about 7.5°F cooler than the thermostat.
  - The garage opens in a regular rhythm.
  - The projector drops off the network about once a day.
  - The guest bedroom sensor battery is at 10%.
- **Release 2.0.0 to `main`** as one package when the owner says so (see the release plan above).

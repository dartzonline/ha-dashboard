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

- `main` holds the stable 1.x releases. It is at **1.32.0**.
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
- Keep personal data (emails, GPS coordinates) out of commits, logs and outside requests.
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

## Done on `home-os` (2.0.0-alpha.1 to alpha.6, all pushed)

| Alpha | What it added |
| --- | --- |
| 1 to 3 | **Home modes** (`modes.py`, `ModeSheet`, mode chip): Home, Away, Night, Guest and Vacation.<br>• Automatic Night runs 22:30 to 06:30.<br>• Away needs every household phone to be away for 15 min and no indoor motion for 15 min.<br>• Guest and Vacation are manual only, and a mode picked by hand holds until the automatic choice changes.<br>• Phones can be listed as tracker ids, `mac:<addr>` or `name:<text>` (Orbi device names).<br>• **Dog care:** the dog is crated in the den when the house is empty. In Away mode the panel watches `sensor.office_temperature_temperature_2` and alerts below 62°F or above 80°F, or when the sensor goes silent. It does not watch in Vacation mode, because the dog is at the sitter. |
| 4 | **Inbox** (`inbox.py`, `Inbox.tsx`) and a **house log** that persists across restarts (`house_log.py`, `HouseLogView`). |
| 5 | **PIN** for important controls and a child lock (`panel_lock.py`, `PinPad`, `PinGate`, Settings → Security), plus a complete **Guest mode** with `GuestWelcome`. |
| 6 | • **Rules in plain words** (`rules.py`, `RulesView`, `RuleEditor`), starting from five templates.<br>• **Arrivals and departures** (`arrivals.py`).<br>• **Holiday lights** (`holiday_lights.py`, `HolidayLightsView`): schedules, season dates, skip tonight, and cost. The house watch leaves these lights alone.<br>• **System page** (`system_status.py`, `heartbeat.py`, `SystemView`). |

## In progress: the 2.0 "Residence" UI (not committed)

- **Where the work lives:** on branch `worktree-agent-a3af613698654c75f`, in the worktree `.claude/worktrees/agent-a3af613698654c75f`. That folder is listed in `.git/info/exclude`, so it exists only on this machine and is not pushed. The work sits on alpha.6.
- **The look:** a style from an expert home designer.
  - Day: warm stone `#ebe5dc`, linen panes `#fbf8f3`, ink text `#24201b`, brass accent `#8a5d33`.
  - Evening: warm charcoal `#151311`, with brass `#d4ab72`.
  - Headings are in a serif, the interface uses Manrope, and numbers use tabular figures.
  - The look follows the sun by default. Settings → Theme → Light can fix it to day or evening.
- **Layout:**
  - A left rail with Home, Lights, Climate, Security, Hatch, Energy and Weather, plus More.
  - A top status bar with a status tray holding the inbox bell and the PIN padlock.
  - A new Home launcher (`HomeLauncher.tsx`) with a greeting and large clock, the mode, cards for weather, security, energy and who's home, the room cards, then the device tiles.
- **Every existing page is kept and restyled:** Flights, Weather, World time, Insights, Climate, Volvo and the others. The older themes can still be chosen in Settings.
- **Screenshots:** taken at 1440×900 in `/private/tmp/claude-501/s/938293807548/scratchpad/ui-mockups/`. That is a temporary folder and may be cleared.
- **Polish fixes requested before approval:**
  1. Make the top bar the same on every page; on Flights and Weather it floats as a separate card.
  2. The Lights page header says "Devices"; it should say "Lights".
  3. On long page titles the callsign in the flight banner is cut off.
  4. The Weather "Today" tab is half empty, and Weather, Volvo, Network and Insights still use bordered sub-cells.
  5. The Flights radar map tiles show "API KEY REQUIRED". Check whether that happens only in the preview.
  6. Hide the mode chip on the Home page, where the launcher already shows the mode.
  7. Fake the clock in the screenshot preview so the day shots say "Good afternoon".
  8. Add fixtures for House log and System so their screenshots show data, and give the Rules fixtures a realistic last-ran state.
  9. Take extra screenshots: PIN pad, guest welcome, inbox, rule editor, and a phone layout at 390×844.
- **After the owner approves:** merge the worktree branch into `home-os` and push it as **2.0.0-alpha.7**.
- **Not yet verified on the Fire tablet's WebView:** fonts, motion and `:has()`.

## Still to do (known gaps and follow-ups)

- The write endpoints for Rules and Holiday lights do not ask for the PIN yet.
- Rule "wait" steps are lost when the add-on restarts.
- When everyone leaves, the departure check and the "Everyone left" rule template may both alert.
- There is an unused `sun_switches` import in `main.py`. Only its migration helpers are still needed.
- Escape closes both the PIN pad and Settings at once.
- The discovery approval card should offer **"Add to Holiday lights"** for festive devices, through `/api/holiday-lights/offer`.
- Checks that use the registry have not been tested against the live HA.
- **Presence setup (owner action):**
  - Give each iPhone a clear name.
  - Set Private Wi-Fi Address to Off or Fixed on the home network.
  - Install the HA app on Swetcha's phone with location set to "Always".
  - `person.anil_bodepudi` has looked out of date.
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

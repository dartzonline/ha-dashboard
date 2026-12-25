# Changelog

Home Assistant's Supervisor shows this file's newest entries as the add-on's "What's new" release
notes, so every version bump in `config.yaml` gets a matching entry here.

## 2.7.1 - 2026-12-25: the Hatch and the salt sensor are back

- The Hatch's light and clock tiles and the salt level follow the new names those devices came back with.
  The softener sensor is found by the end of its name, and may report in feet, inches or metres.
- The Hatch's status lamps and an Echo Show's screen are no longer treated as room lights, so nothing
  switches them off as forgotten.
- A new gadget is offered by its main part (a speaker, a night light) and not by its screen or clock.
- The network map leaves out weather forecasts that a hub publishes.

## 2.7.0 - 2026-12-24: pictures on most pages

- **Lights** shows the front of the house, and its windows, garage and lamps light one by one with the
  real lights. **Comfort, Scenes, Morning and House log** show the house too.
- **Network opens on a map**: every device as a turning 3D web around the router, with Zigbee and Z-Wave
  devices gathered around their hubs and sparks moving along the lines. Drag to spin it, tap a device to
  see what it is, or pick one kind of connection.
- **Energy, AdGuard, Habits, Health and Maintenance** have a picture that follows the
  real thing: the fridge opens, the meter reads this month's use, the battery is as full as the lowest
  one in the house, and so on.
- Downloads has VPN Wi-Fi buttons for `input_select.vpn_wifi_profile`, such as New York and India. An
  automation of your own does the switching.
- Downloads draws the VPN between the computer and the world. Hatch and Photos have a picture while
  they are empty. Any of the pictures can be swapped for your own with the button in its corner.
- Energy uses the meter's own monthly total, so the bill matches Home even when little history is kept.
- Maintenance's list of updates pages instead of running off the screen.

## 2.6.0 - 2026-12-24: the VPN and downloads

- Network has a Downloads tab: whether the VPN is on and where it comes out, and qBittorrent's
  speeds, torrent counts and slow-speed switch.
- Home warns when the VPN is off, and more strongly if torrents are running without it.
- The VPN reading is `binary_sensor.surfshark_vpn`, which your own computer reports to Home Assistant.

## 2.5.0 - 2026-12-23: how busy the computer is

- Two small rings at the top right show how busy the computer is (processor and memory). Tap them for
  disk, running time, the last half hour and, with Glances, the busiest apps.
- The rings can show the computer underneath Home Assistant, not only its virtual machine: set
  `glances_url`, or `homebridge_url` with a Homebridge user name and password.
- Office temperature uses the sensor's new id. Patio, garage entry and media door sensors are on
  Security. A switch or light that Home Assistant no longer has is left off its page until it returns.

## 2.4.0 - 2026-12-22: pictures that show what is happening

- **The house (Security, Climate and Holiday lights):** a drawing of the front of the house. Its
  garage and front door open when the real ones do, the windows and garden lamps light up, and fairy
  lights hang on it while the holiday lights are on. Red means something is open or unlocked, amber
  means a lock is not reporting, orange is heating and blue is cooling.
- **Washer and dryer (Appliances), the robot (Roborock) and the Hatch** are drawn too: blue while a
  machine runs, green when a load is waiting or the robot is cleaning, and the Hatch glows in the
  colour its lamp really is.
- **Your own pictures:** the button in the corner of a picture replaces the drawing with a photo,
  kept on Home Assistant only. The light behind it still follows the state. The Volvo page and the
  den display now come with a picture of the car.
- **Den display:** the car with its charge, range and time left, the thermostat, the house, and
  whatever is running (laundry, vacuum, music, night light) now appear as picture cards, taking
  turns with the others. Alerts moved under the date.
- **Now playing** takes its colour from the cover, and covers from Home Assistant now load.
- **Bin night** shows which bins to take out. Home, Controls and Roborock no longer lose lines at the
  bottom of a small panel when that banner is up.

## 2.3.0 - 2026-12-22: storm prep, laundry and a picture of your car

- **Your car, lit by what it is doing (Volvo page):** add a picture with **Add a picture**. It glows
  green while charging, amber when low and unplugged, red when unlocked or open, and stays dark
  otherwise. A PNG with a transparent background looks best. Pictures stay on Home Assistant.
- **Storm prep (Home and the den display):** when strong wind, a freeze, snow, ice, storms or heavy
  rain are due by tomorrow night, a short checklist appears. The panel checks the garage, outside
  doors, heating and car itself; tick off the rest by hand. The inbox gets one note, and phones too
  for damaging wind, ice, snow or a hard freeze.
- **Laundry done:** phones and the inbox hear when the washer or dryer finishes, and once more if a
  washer load is still there after 90 minutes. Starting the dryer, or tapping **I emptied it**,
  clears it. Phones stay quiet in Night, Away and Vacation mode. The Appliances button on Home shows
  the time left while a machine runs.
- **Dryer time you can trust:** an automatic cycle always claims the same time and then runs over, so
  the time left is learned from past loads on the same setting. It improves with every load.
- **Fixed:** the old laundry reminder never fired for machines that say "finished" only briefly.

## 2.2.0 - 2026-12-22: checks that tell you when they can't tell

- **Not reporting:** a lock, door or sensor that has gone quiet now says so on Home, Security and the
  den display, instead of showing its last known state. The inbox gets an alert, and Away, Night and
  Vacation say which doors can't be confirmed when they start.
- **Before bed (Home, in the evening):** doors, garage, lights and tomorrow's bins, with one button
  to lock up and turn off what was left on.
- **Before you leave (Home and the den display, weekday mornings):** the weather, the car's charge,
  the bins and anything still open.
- **Suggested rules (Rules page):** rules worked out from how the house is used, each with a yes and
  a no. They never unlock a door or open the garage.
- **Comfort (new, in the Menu):** every room against the thermostat over four weeks. Note a change,
  such as a closed vent, and it later says whether it helped.
- **Wearing out (Health page):** weak batteries, devices that keep dropping off the network, the
  fridge and the garage door, with one note in the inbox each Sunday.

## 2.1.1 - 2026-12-22: no built-in phones

- **Household phones are no longer built in.** They come only from the mode sheet (the mode chip on
  Home). After updating, open it and check that every household phone is ticked, then save. With none
  chosen, Away never starts by itself.

## 2.1.0 - 2026-12-22: a house review, a den display and a clearer look

- **House review (new, in the Menu and on Home):** once a week, and on the 1st of each month, the
  panel compares the latest period with the one before and has Google's Gemini point out what is
  interesting. Each observation sits beside the figures it rests on. **Right now** reviews the whole
  house whenever you ask.
  - To turn it on, put a Gemini API key in `gemini_api_key` on the add-on's Configuration tab and
    restart. `ai_review_day` and `ai_review_hour` choose when (Sunday 18:00 if left empty).
  - The panel keeps count of the free daily allowance and switches to another Gemini model when one
    is used up or busy.
  - Google receives device names, daily figures and current states. It does not receive names of
    people, phones, locations, cameras or addresses. On Google's free tier, what is sent may be used
    to improve its products; on a paid key it is not.
- **Den display (new):** open `/echo-den` on an Echo Show for the clock, the den and outside
  temperatures, and one changing card: electricity, the fridge door, the forecast, bins, the review
  and more. Tap for the next card. It dims at night.
- **New look:** cool mist by day, petrol-black by night. Amber now only means "on".
- **Menu:** every section at once, in four groups. The activity log has moved there.
- **Home** fills the screen, with the latest review and what needs attention at the foot.
- **Tiles** lead with the device's name, and every light fits on one screen.
- **Fixed:** the outside temperature no longer sticks when its sensor stops reporting.

## 2.0.2 - 2026-12-17: clearer contrast by day and night

The Day look was too bright for a wall: paper-white cards on pale stone, faint dials and glossy
colour washes. Both looks are now easier to read:

- **Day:** cards are a soft linen rather than white, the background behind them is a shade deeper,
  and every card has a drawn edge and a firmer shadow. Secondary text and borders are darker.
- **Night:** cards, borders and secondary text sit a little further off the background.
- **Thermostat:** the unfilled part of the dial ring, the dial's centre and the − / + buttons are
  all clearly outlined in both looks.
- **Less shine:** the colour washes on the Home cards and behind the climate dial are toned down,
  and switches that are off are easier to see.
- Seasonal and holiday colours get the same treatment.

## 2.0.1 - 2026-12-17: every page fits the screen

A wall panel should be read at a glance, so no page scrolls any more. Pages that were taller than the
screen are split into screens with tabs at the foot, and the panel's rotation steps through them:

- **Home:** the launcher first, then **Controls** (scenes, now playing, Night Mode, the thermostat,
  rooms), then **Devices**.
- **Lights, Security, Climate, Appliances, Scenes:** as many device tiles as fit at a readable size,
  then "Lights 2", "Lights 3" and so on. Tiles keep the same size on every screen.
- **System:** Overview, **Storage & jobs**, Updates and Devices.
- **Habits:** Kitchen & thermostat, then **Batteries & devices**, with every flaky device listed.
- **Volvo:** Today, then **Trips & trends**.
- **Long lists** (Health, System, Habits, Network devices and activity) show what fits and page
  with arrows underneath. Health lists everything instead of stopping at 12.
- **Morning:** the day on the left, its advice on the right; the week's figures sit in one row.
- **Maintenance:** the appliance meters share a column, so the Appliances tab no longer runs off the
  bottom. **Roborock's** service-interval note moves into the Lifetime card.
- **Weather and Flights:** start below a notice such as the bins reminder instead of under it. The
  Today tab's rain outlook moves onto its heading line, so the eight-hour strip fits.

Checked page by page in a headless browser at 1280 x 800 and 1443 x 902 (a Fire HD 10), with a
notice showing.

## 2.0.0 - 2026-12-16: Home Panel 2.0

Everything from the 2.0 previews (alpha.1 to alpha.11) in one release. Your tiles, settings and
history carry over; the lawn lights move into Holiday lights by themselves.

- **New look:** Residence 2.0, warm by day and by evening, year-round and cultural themes, and a Menu
  drawer (the side rail can come back in Settings → Theme).
- **Home modes:** Home, Away, Night, Guest and Vacation, with phones telling who is home, and dog-care
  alerts on the den temperature while everyone is out.
- **Safety:** a PIN for doors, the garage, the siren, settings, rules and Holiday lights; a child lock;
  and a Guest mode with a welcome card.
- **Rules in plain words**, arrivals and departures, **Holiday lights** with schedules and costs, an
  **inbox**, a **house log** and a **System** page.
- **Habits:** fridge, pantry light, thermostat flip-flops, low batteries and flaky devices.
- **Home:** needs-attention chips, quick scenes, now playing, live room cards, the thermostat card,
  and a dim **night clock** from midnight to 6 am.
- **AdGuard** has its own page again.
- **Faster:** the first screen downloads about a sixth of what it did, the house snapshot is about a
  twelfth, and Home Assistant is asked for every state far less often.

## 2.0.0-alpha.11 - 2026-12-16: Habits, rooms, now playing and a night clock (preview)

**Habits page.** A new page in the Menu, from a week of the house's own history:
- **Kitchen:** fridge door opens today against your usual, as a week of bars, and the pantry light:
  minutes on today and how often it was left on. One tap turns on "turn the pantry light off 2
  minutes after the door closes".
- **Thermostat:** how often it switched between heat and cool, today and this week, and what to do
  when it flip-flops.
- **Batteries & devices:** every battery at 30% or less, lowest first, with a "Replaced" button,
  and the devices that keep dropping off the network.

**Home.**
- **Needs attention:** chips for a nearly flat battery, a flip-flopping thermostat, the pantry
  light left on, or a busier fridge than usual. Each opens Habits.
- **Quick scenes:** your scenes and routines as one row of one-tap buttons.
- **Now playing:** when a TV or speaker is playing, what's on with pause and volume. The Hatch's
  sound machine is left out.
- **Rooms:** live cards for each Home Assistant area with lights on, temperature and anything open
  or unlocked. Tap one for that room's lights and switches.

**Night clock.** From midnight to 6 am, after two minutes untouched, the panel shows a big, dim clock
with the outside temperature, the home mode and whether every door is shut. A tap wakes the
dashboard for 15 minutes, and that tap never reaches what is underneath.

## 2.0.0-alpha.10 - 2026-12-16: Bring over your settings (preview)

**Copy settings from the stable panel.** The preview keeps its own data, so it started without the
household's settings. Settings now opens with "Bring over your settings": one tap copies guest Wi-Fi
(with its password), quick links, Night Mode lights, the lights auto-off must never touch (the Hatch),
bin night, the morning run, the Hatch schedule, phone alerts and the energy rate and fixed charge from
the stable Home Panel. It only reads from the stable panel, asks for the PIN like any settings change,
and accepts only an address on the home network. Shown on preview builds only.

**Thermostat on Home again.** The thermostat quick card is back beside Night Mode on Home.

## 2.0.0-alpha.9 - 2026-12-16: Faster everywhere, and an AdGuard page (preview)

**Faster first load.** The first screen now downloads about 130 KB instead of about 770 KB. Settings,
Weather, World time, the Mode, Share and Security sheets, the event log and the seasonal effects load
on first use, and the common ones are fetched in the background once the panel is idle, so the first
tap still opens instantly. Built files are precompressed (brotli and gzip) and cached by the browser
for a year, since each name changes with its contents; React sits in its own file, so an update
only re-downloads the panel's own code.

**Lighter live data.** The full house snapshot shrinks from about 500 KB to about 40 KB on the wire,
by dropping fields the panel never reads and compressing API replies. Live updates are about a third
of their old size. JSON is encoded with orjson, about ten times faster.

**Less work for Home Assistant.** Features that read every state at the same moment now share one
fetch, reused for two seconds and dropped after any device command. The add-on also compiles its
Python once at build time instead of on every start.

**AdGuard page.** AdGuard Home has its own page in the Menu again (it is still a tab on Network).

## 2.0.0-alpha.8 - 2026-12-16: Closing the known gaps (preview)

**PIN covers Rules and Holiday lights.** With a PIN set, adding, changing, switching on or off and
deleting a rule, and changing the Holiday lights schedule or its lights, now ask for the PIN
("Changing settings"). Running a rule now, Skip tonight and All on/off follow "Routines" (off by
default). Reading never asks, and the child lock and Guest mode guard everything as before.

**Rule waits survive a restart.** "Wait N minutes" is saved with the rules, so an add-on restart or
update no longer drops the rest of a rule. A wait that came due while the add-on was down runs as soon
as it is back, unless it is more than an hour late; then it is skipped and noted in the rule's activity.

**One alert when everyone leaves.** If an "Everyone left" rule sends a phone alert, the built-in
departure check stays quiet that minute. If the rule doesn't fire, the departure check still sends.

**"Add to Holiday lights" on new devices.** After approving a festive device (a tree, a wreath, string
lights), the confirmation card offers to add it to Holiday lights, unless it is already there.

**Fixes.** Escape now closes only the PIN pad, not Settings underneath it. Removed an unused import.

## 2.0.0-alpha.7 - 2026-12-15: Residence 2.0 UI and year-round themes (preview)

**Residence 2.0 look.** Warm stone and linen panes by day, warm charcoal and brass by evening, serif
headings over Manrope, and tabular numerals across every reading. Follows the sun by default; Settings
can fix the panel to Day or Evening, or switch back to the 1.x styles.

**Full-width layout and drawer.** Replaced the permanent side rail on tablets and desktops with a
top-left Menu button and slide-over drawer, plus a one-tap Home button on every other page. The
persistent side rail can still be turned on in Settings → Theme, and phones keep the bottom dock.

**Home launcher & Weather.** A redesigned Home page (`HomeLauncher`) with a greeting, large clock, mode
pill, glance cards (Outside, Security, Energy, Who's home), room cards, and deduplicated device tiles.
The Weather page adds a daylight sky treatment by day and an 8-hour strip on the Today tab.

**Year-round seasons and cultural themes.** Automatic palettes and subtle ambient effects for **Winter**,
**Spring**, **Summer**, and **Fall**, plus toggleable occasion themes for **Ugadi** (lunar),
**July 4th**, **India Independence** (Aug 15), **Halloween**, **Diwali** (lunar), and **Holidays**.
Settings → Theme lets you pick a theme per season (or stay on your regular palette) and gives every
seasonal palette a high-contrast daytime linen tint.

**Fixes.** Unified the top bar on Flights and Weather, prevented long page titles from clipping the
flight callsign, disabled broken keyless basemap tiles, portaled the Rule editor above the shell, and
stopped System row labels from wrapping mid-word.

## 2.0.0-alpha.6 - 2026-12-15: Rules, arrivals, Holiday lights and System (preview)

**Rules.** A new Rules page for house rules that read like sentences: "When Pantry door is closed for
2 minutes, turn off Pantry light." A rule starts from a device changing, a time, sunset or sunrise, the
home mode, or the first person home / everyone leaving. It can switch things on or off, lock doors,
close the garage, wait, change the home mode, send a phone alert or show a message on the panel.
Rules can never unlock a door or open the garage. Five ready-made rules add with one tap (switched off
until you turn them on).

**Arrivals and departures.** The Rules page shows who came and went and when. When everyone leaves,
one phone alert lists anything still unlocked, open or on.

**Holiday lights.** The lawn lights' schedule is now a Holiday lights page for every festive light (the
tree, landscape and backyard string lights too). Each runs sunset to sunrise, sunset to a time, between
two times, or always on, optionally within a season (say Nov 20 – Jan 6). One tap skips tonight or
switches everything on or off. Each light shows tonight's times, hours lit and cost. House watch no
longer switches off a light the Holiday lights group is keeping on.

**System.** A new page with versions and waiting updates, offline devices, low batteries, the Home
Assistant connection, how many days of history are kept, the new-device check, disk use, and when each
background job last ran. Its headline says "All systems normal" or how many things need attention.

## 2.0.0-alpha.5 - 2026-12-15: PIN and Guest mode (preview)

**PIN.** Set a PIN (4 to 8 digits) in Settings, Security. Once set, the panel asks for it before
unlocking a door, opening the garage, sounding a siren or changing settings, and optionally before
routines and Night Mode. Locking doors and closing the garage never ask. The add-on itself checks
it, not just the tablet. After the PIN, controls stay open for 5 minutes; tap the open padlock at the
top to lock sooner. Five wrong tries pause the pad for a minute, longer after that. **Child lock**
makes every control ask for the PIN.

**Guest mode.** A welcome card with the guest Wi-Fi QR code on the Home page; Settings and the
activity log are hidden; every protected control asks for the PIN; leaving Guest mode needs the PIN.

## 2.0.0-alpha.4 - 2026-12-15: Notifications inbox and house log (preview)

**Inbox.** A bell in the top bar shows how many alerts are open. Tap it to see every alert in one
place: house watch, bin night, new devices and everything sent to phones (including the dog alerts),
most urgent first. Mark each done, or look back in the Done tab. Urgent alerts stay as a banner on the
panel until someone taps "Got it".

**House log.** A new page with a searchable record of doors, locks, lights, motion, people coming and
going and more, kept for 90 days. It survives reloads and Home Assistant restarts, so "when did the
patio door open yesterday?" has an answer. Pick a day, filter (doors, locks, lights, motion, people),
or search; tap a row to see only that device.

The mode button no longer breaks the page if the add-on answers without a mode.

## 2.0.0-alpha.3 - 2026-12-15: Phones by MAC or name; the dog is at the sitter's on Vacation (preview)

**Phones by MAC address or name.** A household phone can be added by the MAC address or the name the
Orbi shows for it, not only by one Home Assistant tracker. It keeps counting when Home Assistant
makes a new tracker for the same phone. For an iPhone that needs its Private Wi-Fi Address set to Off
or Fixed (for the MAC), or the phone renamed from "iPhone" in Settings, General, About (for the name).

**Vacation.** The den is no longer watched on Vacation, when the dog is at the sitter's; only Away.

## 2.0.0-alpha.2 - 2026-12-15: Household phones and the dog (preview)

**Who counts as home.** The household phones are chosen in the mode sheet. Away also waits for 15
minutes with no motion indoors, so one phone dropping off the Wi-Fi never locks up with someone home.

**The dog.** While Away or on Vacation the den's temperature (the office sensor) is watched. If it
stays below 62°F or above 80°F for 10 minutes, or the sensor stops reporting, the household's phones
are told (again every 2 hours while it lasts). The mode sheet shows the den's temperature, and the
range and sensor can be changed there. Modes never change the thermostat.

## 2.0.0-alpha.1 - 2026-12-15: Home modes (preview)

Preview builds install as a separate add-on, *Home Panel Preview*, on port 8001, so the regular panel
keeps running while these are tested. They are released together as 2.0.0.

**Home modes.** A mode button at the top left shows Home, Away, Night, Guest or Vacation, and opens a
sheet to change it.
- **Automatic:** Night between 10:30 pm and 6:30 am. Away once every chosen household phone has been
  off the Wi-Fi for 15 minutes, then Home when one comes back. No phones chosen means no automatic
  Away, because Home Assistant's own presence was found to be days out of date.
- **By hand:** a picked Home, Away or Night holds until the automatic choice next changes. Guest and
  Vacation hold until changed by hand.
- **What each does,** each switched on or off in the sheet's settings: Away locks the doors and switches
  lights off (never the Hatch, landscape or holiday lights). Night can run the Night routine. Guest
  hides personal pages (car, flights, photos, network, health, maintenance, energy, scenes). Vacation
  locks up, switches lights off, and switches chosen lights on and off in the evening until 11 pm.

## 1.32.0 - 2026-12-15: Asks before removing tiles for devices that are gone

When a tile's device has disappeared from Home Assistant for a day, or been offline for a week, a
card asks whether to remove the tile: **Remove tile** (with Undo) or **Keep** (asks again in 30 days).
Tiles whose device was already gone before this release (such as the old Hatch "My Rest" entities)
are asked about straight away. The add-on keeps its own record of how long each device has been gone,
because Home Assistant resets that on every restart.

## 1.31.0 - 2026-12-15: New devices ask to join the dashboard

**New device found.** The add-on now checks Home Assistant every five minutes for devices that were
not there before. Each one gets a card on the panel with its name, where it is, and a suggested page:
change either, then **Add to dashboard** or **Not now**. Nothing is added without that tap, and
**Undo** stays offered for a few seconds after adding. One card per device, for its main control (a
light, switch, lock and so on), never its diagnostic sensors. If phone notifications are set up, a
phone hears about it too. Devices that were already in Home Assistant before this release are not
proposed; the Configure panel's *New devices* tab still lists them.

**Live updates no longer drop.** Asking Home Assistant for its device list returned more than the
connection accepted, which closed it: the request failed and every tablet briefly lost live updates.

## 1.30.2 - 2026-12-15: Living room Christmas tree

The living room Christmas tree's plug has a tile on the Lights page.

## 1.30.1 - 2026-12-13: Hatch clock stays off outside its schedule

The Hatch clock is now off outside the night and day windows. It was left on. Switching the schedule
off puts the clock back on.

**Statistics.** A read-only `GET /api/statistics?ids=...&days=90` returns Home Assistant's daily
averages and totals for up to 50 sensors, up to a year back.

## 1.30.0 - 2026-12-13: Hatch page, clock schedule and sunset lights

**Hatch page.** A new page for the Hatch reflashed with ESPHome: night light colour and brightness,
sounds and volume, the clock, and the schedule.

**Night schedule.** The night light is held on red from 7 pm to 7 am. The clock shows for ten seconds
of every minute through the night and from 11 am to 5 pm, and stays on the rest of the time. The
times are set on the Hatch page.

**Never auto-off.** The house watch no longer switches off the Hatch's night light or clock.

**Christmas lights.** Both outlets of the outdoor plug run from sunset to sunrise.

**New tiles.** The Hatch, the lawn plug, Porch light 1, the landscape lights and the fridge's express mode.

## 1.29.2 - 2026-11-17: Fixes the 1.29.1 install failing

1.29.1 could not be installed: its build stopped on a new test file that the production type check
does not accept, so Home Assistant kept the old version. This release has the same changes as 1.29.1
(the Fully Kiosk crash fix, lighter map images and the overnight refresh) and builds. The test now reads
its stylesheet in a way the production build accepts, and was checked to still catch the bad layout.

## 1.29.1 - 2026-11-17: Fixes Fully Kiosk closing by itself

**The cause.** The Maintenance page's *Appliances* tab (added in 1.26.0) used a layout the browser could
not settle: loading it took the page from about 300 MB to over 700 MB within seconds and froze it. On a
wall tablet the rotation reached that tab every few minutes, so Fully Kiosk ran out of memory and was
closed, which also looked like the screen turning off. Found by loading each page in a headless browser
and watching its memory, then confirmed gone: the rotation now runs a full loop without it.

**Lighter, same look.** The World map's two images are now 1600 pixels wide instead of 2700 and 2400, which
takes their decoded memory from about 26 MB to about 10 MB with no visible difference at screen size.
Themes, effects and every feature are untouched.

**Safety net.** The panel now refreshes itself quietly around 4 am, once it has been up for a day, and
also if its memory ever climbs past a safe level. It never does this while a sheet, the menu or search is
open, and it comes back on the same page with the same theme.

## 1.29.0 - 2026-11-16: Version and release date in Settings, quieter Wi-Fi password

**Settings shows the version.** At the top of Settings: which version is running, the day that version
was released (read from this changelog), and the copyright line.

**Wi-Fi password.** The Share sheet no longer writes the Wi-Fi password under its QR code. The QR
carries the password, so nobody needs to read it. A *Show password* button reveals it for a device that
cannot scan, and *Hide password* puts it away again.

## 1.28.0 - 2026-11-16: One Share button for every QR code

**Share.** The QR button moved to the top-left, next to the menu. One tap shows every QR code at
once, each with its name underneath: the Wi-Fi (with its name and password), Home Assistant, and any
links you add. The whole sheet closes itself after 30 seconds (a countdown runs along the bottom), or
as soon as you tap outside it.

**Links.** Settings has a new *Share* tab (the old Wi-Fi tab) with a *Links* section: a name and a web
address for each, such as Hubitat, Plex or Homebridge, with one-tap name suggestions. Up to 12. Home
Assistant is always included and its address is worked out from where the panel is served, so there is
nothing to type. The links are saved on the add-on, never in the code. They only open on phones that
are on your home Wi-Fi.

## 1.27.3 - 2026-11-16: Keeps the tablet screen on

The dashboard now keeps the screen awake while it is open. It asks for a screen wake lock and, on a
plain-http panel where browsers don't offer one, plays a hidden one-pixel video, which also holds the
display on. A *Keep the screen on* switch (Settings, Theme) turns it off; it is on by default. The
app never previously held the screen awake, so a kiosk browser's own screen-off timer or the
tablet's sleep setting may still win: see the README for the two device settings that make it
certain.

## 1.27.2 - 2026-11-16: AdGuard tab polish

- The hero button now offers **Switch filtering on** when protection is on but filtering is off.
- Added an add-on update badge when a newer AdGuard Home version is available.
- Compact Y-axis tick formatting (`k`) on the lookups and blocked history charts.
- Filter switches now handle `unknown` states and show busy feedback while toggling.

## 1.27.1 - 2026-11-16: AdGuard tab fits the screen

The last filter row on the AdGuard tab ("Query log") was cut off at the bottom of the screen. The
rows are tighter, so all five switches show.

## 1.27.0 - 2026-11-15: AdGuard tab

**AdGuard on the Network page.** A third tab shows whether ad blocking is actually working: one
status card ("Blocking ads and trackers", or "Protection is off" / "Filtering is off" in red, since
ads are only blocked while both are on), lookups, blocked, block rate and answer speed over 24 hours,
a switch for each filter (filtering, safe browsing, parental control, safe search, query log), and a
24-hour strip of when protection was on. Four 24-hour charts (lookups, blocked, block rate, answer
speed) sit beside the switches, and each filter shows how many lookups it has caught. Turning protection or filtering off takes a second tap. The
tab shows a red badge if AdGuard is linked and not blocking.

It reads Home Assistant's AdGuard Home integration. Until that is linked, the tab says so and walks
through adding it (Settings, Devices & services, then AdGuard Home), and shows the add-on's version.

## 1.26.0 - 2026-11-15: One screen, no scrolling

**Pages that fit the screen.** Volvo, Network, Maintenance, Health, Roborock and Climate no longer
scroll on a tablet. Long pages are split into tabs along the bottom, most important first, and the
automatic rotation steps through every tab in turn, the way it already does for Morning and Insights:
- **Maintenance:** Needs attention (what to replace, faults, updates), Consumables (with the salt level), Appliances (heating and cooling, fridge, garage door, washer and dryer).
- **Network:** Internet (speeds, uptime, throughput, router, interruptions), Devices (what keeps dropping off, who is connected, recent activity).
- **Health:** Attention (the most severe items first, with a count of the rest, plus backups) and Entity registry.
- **Roborock:** Vacuum (status, controls, consumables) and Dock & care.
- **Climate:** the thermostat sits beside the room tiles.
- A tab shows a count when something on it needs attention.

**Volvo.** The leaving card is first. Charging, trip and service sit side by side with the three trend
charts under them. Closures and tyres are minimised to a bar at the bottom: touch one to open it over
the page, and it turns amber and says what is wrong ("Unlocked", "2 open", "1 low") when something is.

**Calmer top corner.** The Live, activity and rotation controls are small icon buttons. The rotation
button shows a thin ring that drains as the next page approaches instead of "14s" or "Paused".

**Cleaner data pages.** Seasonal decorations fade back on the figure-heavy pages (Volvo, Maintenance,
Health, Network, Roborock, Insights, Energy), so nothing drifts across a number being read.

**World map.** NASA moved the map images, which left the map blank. The two images are now bundled
with the dashboard, so the map no longer depends on NASA's servers.

## 1.25.1 - 2026-11-15: Pantry light timing, energy meter picker, privacy

**Pantry light.** The light now gets its full 10 minutes from when it was switched on. It was
timed from when the door opened, so with the door (or its sensor) reading open for hours, the
light went off seconds after anyone switched it on.

**Whole-home energy meter.** Insights no longer has a utility meter's entity id written into it:
it finds the meter the same way the Energy page does, and the Energy page has a new *Meter*
picker to choose it by hand (or go back to *Automatic*).

**Privacy.** The world clock's home city and position now come from Home Assistant's own
`zone.home`, and personal details (an account number, a street address, an IP address, a town
and precise coordinates in tests) were removed from the code and its history.

## 1.25.0 - 2026-11-12: Car mornings, room balance, fridge and AC checks, tablet fit

**Charging & electric driving.** The car page adds up the week: how many times the car charged,
roughly how many kWh that took from the wall and what it cost at your electricity rate, what a
full charge costs, how fast it charges (and whether that is a standard wall outlet), and how many
of the miles driven were electric. Gas used and miles per gallon on gas sit alongside, with the
last few charging sessions listed. It is worked out from the battery level, so the figures are
estimates; a charge rise without the cable plugged in (regenerative braking) is not counted.

**Plug in the car.** After dark, a plug-in car parked under 30% and not plugged in shows on the
Health page and sends one phone reminder that evening.

**Room balance.** A new Rooms tab on Insights compares every room with the thermostat over the
past week, by night, morning, afternoon and evening: which rooms run warm or cool, when it is at
its worst, and what to try (a vent, blinds, a draughty window). A sensor whose reading has not
moved for days is called out as stuck rather than mistaken for a hot or cold room.

**Garage light.** A garage light left on with the garage door shut gets its own, much shorter
limit: a warning at 15 minutes and switched off at an hour. It is timed from whichever came
later, the light coming on or the door closing, and can be switched off in one tap from Health.

**Leaving with the car.** The Morning page (and the car page) learns when the car usually leaves
from the first garage-door opening each morning, weekdays and weekends separately, and shows the
charge it will have by then: "43% now, 100% by 8:30". It says when the car needs plugging in to
be ready, and on a cold or hot morning offers a two-tap "Warm up the car" or "Cool down the car"
using the car's own climate start. Nothing starts on its own.

**Fridge efficiency.** The Maintenance page compares the fridge's last two weeks with its usual
daily use over the three months before, from Home Assistant's long-term statistics, with a
16-week trend line and what it costs a year. A rise brings advice (coils, door seals), and a
freezer or fridge set colder than it needs to be is pointed out.

**Heating & cooling.** The Maintenance page shows how long the heating or AC ran each of the last
seven days against the outdoor temperature, how long a typical run lasts, and, once a few weeks
are logged, whether it now runs longer than it used to in the same weather (the usual sign of a
clogged filter). Tap "I changed the filter today" to track days and run hours since.

**Fits a 10-inch tablet.** Checked page by page at 1280 x 800 (a Fire HD 10 in landscape):
long pages (Health, Maintenance, Morning, Volvo, Network, Roborock) now scroll instead of
squeezing their headers under the first card; Morning's content no longer slides under its pager;
Weather and Flights start below the real height of the top bar instead of under it; flight rows
keep the route beside the flight number instead of spilling into the next row; battery names on
Insights stay on one line; and room balance has its own Insights tab, two rooms across, instead of
squashing the temperature chart. Names Home Assistant doubles up ("Media Door Door") are tidied.

## 1.24.0 - 2026-11-11: Share Wi-Fi, routines, dropouts, backups, opener health and air

**Share Wi-Fi.** A new button in the top bar shows your Wi-Fi as a QR code with the network name
and password, for guests to scan with a phone camera. It closes itself after 45 seconds (a
countdown shows how long is left) or the moment you tap outside it. Set the network up once in
Settings > Wi-Fi: it offers the network your own devices are already on, supports WPA, WEP and
open networks, and handles hidden ones. The password is kept on the add-on and is only sent to
the screen when the button is pressed; it is never part of the ordinary settings response. The QR
code is drawn by a small encoder built into the dashboard, and every code was checked by decoding
it with a real barcode reader.

**Routines from a door.** The patio door's history shows regular visits, such as a morning, an
afternoon and a late-evening trip. The dashboard learns those times, shows on the Morning page
whether each has happened today, and sends a phone nudge when one is 30 minutes late (once, and
only within two hours of its usual time). Turn the nudges off with *Missed routines* in
Settings > Reminders.

**Keeps dropping off.** The Network page lists the devices that disconnect most over the past
week, with their IP and MAC address so they can be found: Wi-Fi clients that leave and rejoin, and
gear that goes unavailable, with the hour it usually happens. Home Assistant restarts are ignored.

**Backups at a glance.** The Health and Morning pages show the last good automatic backup, the
last attempt and its result, and the next one scheduled, and say plainly when every attempt since
the last good one has failed.

**Garage opener health.** The Maintenance page now measures how long the door really takes to open
and close (not the opener's typed-in setting), compares this week with last, counts trips and
mid-close reversals, and counts the opener's Wi-Fi drops. It flags a door that slows by 15% or more.

**Air quality advice.** The Morning page compares the air outside with the air inside and the
purifier: shut the windows and run the purifier on high when it's smoky outside, open them when the
air is good and the day is mild, and what to do with the purifier when indoor PM2.5 climbs.

## 1.23.0 - 2026-11-11: Morning run, a working energy page, salt you can trust

**Fixed: every multi-day chart showed one day, or nothing.** Home Assistant's history endpoint
returns only the first 24 hours after the start unless an end time is given, and the dashboard
never gave one. A 30-day request came back as a single day from a month ago, and as nothing once
that was past the recorder's retention. Every request now covers the whole window.

**The Energy page works.** It now reads the SmartHub whole-home meter: about $74 so far this month
against $3.43 before. The top row shows whole-home yesterday and this month, with the tracked
appliances in their own card. Bills use the actual tariff: $0.1091/kWh (delivery $0.022546 +
transmission $0.020688 + base power $0.0659) plus the $32.50 monthly service charge, prorated so
far and in full for the projection. Both are editable on the page.

**Morning run.** Weekdays from 7:30 to 9:45 (set in Settings > Reminders):
- **Before you leave:** a card on Home and the Morning page checks rain, jacket weather, whether
  the car is locked, car doors and windows, and range.
- **The departure:** the first time the garage opens.
- **While you're out:** the card lists anything left unlocked, open or on. *Secure the house*
  locks the house doors and switches off lights and media, after a confirm, and never touches
  the car or the toddler's sound machine. Phones hear about it after five minutes if
  notifications are on.
- **Vacuum:** optionally starts once you're out and the house has had no motion for ten minutes.

**Replace now.** Worn filters and brushes, cleaning jobs that are overdue, salt, and a faulty
salt sensor, in one list on the Maintenance and Morning pages. *Add to list* puts the refill on
the Home Assistant shopping list.

**Salt you can trust.** The salt sensor stopped reading on November 1, and Home Assistant turned
"no reading" into 0%, so the refill was never noticed. The dashboard now says the sensor is not
reading, or offline, instead of showing an empty tank. Once it reads again, it logs a level every
six hours and notices refills. It works out how fast salt is used and warns (and notifies) about
ten days before the tank reaches 20%.

**House watch:**
- **Presence:** any motion in the last hour means someone is home, whatever the phones say, so
  the away rules stop firing while people are in the house.
- **Car:** the car's lock is no longer treated as a house door. An unlocked car is only flagged
  when the garage is open after dark (critical). The garage open after dark on its own stays
  critical.
- **Pantry light:** switched off once the pantry door has been left open ten minutes.

**A sharper, calmer Fall.** Crisper contrast and a deeper, cleaner palette with a burnt-orange
accent. There are fewer and quieter leaves, a soft amber ground glow in place of the leaf pile,
and a smaller, crisper harvest moon.

**Taps are a surprise again.** Popping a visitor now picks one of five reactions at random:
- the burst
- a swirling vortex
- a shower (acorns, ornaments or candy that tumble down)
- glowing ripples
- a critter that runs off: a squirrel, a snow bunny or a bat

## 1.22.0 - 2026-11-10: Bin night, phone notifications, plant care and a weekly report

**Bin night reminders.** Trash goes out every Thursday and recycling every other Thursday: this
week is trash only, and recycling is next on November 19. On Wednesday a banner shows on every
page from 4 pm until 10 pm, with a toast every 30 minutes. It reads "Trash out tonight", or
"Trash and recycling out tonight" on recycling weeks. On pickup morning it asks once more until
10 am. Tap *Bins are out* and the reminders stop for that week, on the dashboard and on phones.
The pickup day, recycling weeks, reminder window and interval are all in Settings > Reminders.

**Phone notifications** through Home Assistant's notify services (the Home Assistant phone app).
Pick the phones in Settings > Reminders and choose what to hear about:
- **Bin night:** each reminder replaces the last on the phone instead of stacking up.
- **Weather warnings:** today's and tonight's anytime; tomorrow's from 5 pm the evening before.
- **Critical house alerts:** such as the garage open after dark or a freezer warming up.
- **The weekly report:** Sunday at 7 pm.

Each notification is sent once. Quiet hours (10 pm to 7 am by default) hold back everything except
critical house alerts. *Send a test* checks the phones are reachable.

**Plant care.** The Morning page's Today panel adds a Garden section. It reads the soil moisture
sensors against the next 24 hours of rain. You get "Skip watering Lawn maple: 0.4 in of rain is due
tonight", "Water it today" when the soil is dry and no rain is coming (water early when it will be
hot), and "Pause the sprinklers" when rain will do the watering.

**A weekly house report** on a new *Week* panel of the Morning page. It shows how many things
house watch noticed, lights left on and for how long, what was switched off for you, the garage,
locks, doors and windows after dark, and oven and fridge alerts. Each is compared with the week
before, along with what came up most often. House watch now keeps its log for 15 days on disk, so
the report and the overnight history survive add-on restarts.

## 1.21.0 - 2026-11-10: Morning brief, forecast alerts, weather effects and a watchful house

**A Morning page that runs itself.** From 5 to 11 am, rotation brings the new *Morning* page round
first and again every half hour, stepping through three panels:
- **Today:** a greeting, the high and low, the sky, sunrise and sunset, how the daylight is
  changing, and what to do about today and tonight's weather.
- **Around the house:** what happened overnight (what was left open or on, when and for how
  long, and what house watch switched off), what needs attention right now, and the one-tap
  *Turn off what's left on*.
- **Ahead:** the next three days and anything worth preparing for, plus the Christmas countdown
  in December.

It stays in the sidebar the rest of the day. Layouts saved before this release pick up the new
page on their own.

**Forecast alerts that say what to do,** taken from the hourly forecast for today, tonight,
tomorrow and the two days after:
- **Wind:** windy (secure the patio furniture, trampoline and bins) and damaging winds.
- **Leaves:** windy leaf days (the gutters will fill).
- **Snow:** heavy snow (move the car, shovel and salt by the door) and light snow.
- **Ice and cold:** freezing rain; hard freeze, freeze and frost (hoses, pipes, plants).
- **Rain and storms:** heavy rain (gutters, windows, cushions), rain with its start time, and
  thunderstorms.
- **Heat and air:** hot and extreme heat (blinds, watering early, pets), muggy (dehumidifier),
  very dry air, high UV, and morning fog.
- **The pleasant ones:** a lovely evening to eat outside, a cool night to open the windows, a
  good day to line-dry laundry, and much colder or warmer tomorrow.

Warnings for today, tonight and tomorrow also appear at the top of the Home page; tap one to open
the brief.

**Weather effects all year, from the live weather.** Rain slants with the wind and splashes when
it pours. Thunderstorms flash. Fog drifts, snow falls and hail bounces. Gusts streak across the
screen. Sunny days get soft rays, with a heat shimmer when it is hot. Clear nights twinkle with
stars and the odd shooting star, plus fireflies on summer nights. Clouds drift by, and spring
blossom falls on dry days. Turn them off with *Weather effects* in Settings > Theme.

**House watch notices much more:**
- **After dark:** doors and windows open more than 30 minutes, the garage open more than 15
  (critical), and locks unlocked more than 30 (critical).
- **Rain:** windows open while it is raining.
- **Away:** doors and windows open, the garage open, and heating or cooling an empty house.
- **Daylight:** porch, patio and other outdoor lights on in daylight.
- **Kitchen and fridge:** an oven or stove on more than an hour, and a fridge or freezer running
  warm.
- **Around the house:** laundry finished and waiting, and a bathroom fan left running.

Outdoor lights and bath fans join *Turn off what's left on*. House watch keeps a 48-hour log of
what it saw for the morning brief; the log starts over when the add-on restarts.

## 1.20.0 - 2026-11-10: Fall, seasons that change on their own, and a livelier Christmas

**A new Fall theme for November.** Leaves tumble down in three depths, drift with the real wind
and pile up along the bottom of the screen. A gust sweeps a handful across now and then, geese
fly south past a soft harvest moon, and a turkey, owl, acorn, mushroom, apple or pie visits the
middle of the screen.

**Themes change with the seasons.** Settings > Theme > *Change with the seasons* (on by default)
shows Halloween in October, Fall in November and Holidays from December 1 to January 6, then
your chosen palette the rest of the year. A tablet left running switches at midnight on its own.
Turn it off to pick any palette all year.

**More Christmas.** Seven new visitors: Santa waving, a reindeer, a penguin, a nutcracker, a snow
globe, hot cocoa and a stocking. Gifts parachute down from Santa's sleigh, the northern lights
shimmer in now and then, and snow settles on the top edge of the dashboard's panels. From
December 1 the header counts the sleeps to Christmas.

**Effects that feel alive.**
- Tap a visitor to pop it in a burst of snow, leaves or sparks. Tap the sleigh to drop a present.
- Each character moves its own way: sliding, hopping, swinging, dropping in or floating.
- Snow falls in three depths. It thickens when your forecast says it is snowing and slants with
  the wind. Frost creeps into the corners when it is below freezing.
- Choose Light, Medium or Blizzard intensity in Settings > Theme.
- Effects fade back while a dialog is open, thin out at night and pause while the screen is off.

**House watch looks after more.**
- Christmas lights are never switched off for being left on.
- Watering is shut off at once when it is 2°C or colder outside.
- Space heaters are flagged after 3 hours (critical at 6), or after 30 minutes when everyone is
  away. They are only warned about, never switched off automatically.
- The Health page has a *Turn off what's left on* button. After a confirmation, it switches off
  every light, speaker, sprinkler and heater left running. Doors, locks and garages are never
  touched.

## 1.19.0 - 2026-11-02: A snowy Holidays theme

**The Holidays palette now moves like Halloween does.** Snow falls in layers, from fine drifting
specks to large slowly turning snowflakes, and soft snow drifts settle along the bottom edge.
Twinkling string lights droop across the top of the screen. Every so often Santa's sleigh crosses
the sky behind a red-nosed reindeer, and a shooting star streaks past. In the middle, a visitor
fades in at a changing spot, rotating through a snowman, a decorated Christmas tree, a gingerbread
man, a wreath, a gift, a candy cane and a bell. All of it is drawn locally (no images or sound),
is hidden by the Seasonal effects toggle, and respects reduced-motion settings.

## 1.18.0 - 2026-10-16: Light auto-off settings

**Choose which lights are switched off, and when.** Settings has a new *Light auto-off* tab. Set
the number of minutes a light may stay on before house watch switches it off (1 to 1440; the
default stays 4 hours), and add or remove lights from a "never switched off" list. The nursery clock
is on that list by default. The warning still appears at two hours, or halfway to the switch-off
time when that comes sooner, and the Utility rail follows the same settings. Landscape lighting and
light groups remain exempt. Changes apply immediately, without restarting the add-on.

## 1.17.0 - 2026-10-10: House watch and bigger Halloween cast

**Things left on or open now get noticed automatically.** A new house-watch check reads how long
a light has been on, a door or garage has been open, a lock left unlocked, irrigation has been
running, or the fridge door ajar -- and raises it as a Home health attention item once it has
gone on too long (30 minutes for most; 5 minutes for the fridge). Lights left on past two hours
and irrigation past one hour are switched off automatically after a further grace period (4h and
2h), landscape lighting and light groups are exempt, and the Utility rail now surfaces the
longest-running light directly. Garages and locks are only ever warned about, never acted on.
Errors always fail safe: an unreachable device is retried later rather than hammered, and a
missing timestamp leaves the entity alone.

**Bigger, more varied Halloween visitor.** The center-stage apparition that alternates with the
jack-o'-lantern was capped at a tiny 150px -- now closer to twice that size so it reads from
across the room. Three hand-drawn characters (a ghost, a skull, and a black cat) join the
rotation of photographic cutouts.

## 1.16.1 - 2026-10-02: Full-panel radar and Halloween props

**Weather radar fills the lower panel.** The map is now edge-to-edge, with an overlaid
play/pause button and timeline, floating heading and zoom controls, and expandable dry-weather
details. Weather-specific CSS classes prevent the Flights page's circular radar styles from
turning the precipitation map into a circle after navigation.

**More Halloween appearances.** Ghosts float along all four screen borders with varied starting
points, speeds, and drift offsets. In the middle, a jack-o'-lantern alternates with randomly
selected photographic cutouts at changing positions. The photos include The Shining axe,
a Halloween costume knife, Pennywise cosplay and balloon, a Scooby-Doo mascot, a Harry Potter
wand, and a Beetlejuice theme-park character. They are bundled locally with source credits and
licenses linked from Theme settings; costume photos are not represented as screen-used props.
Gentle fades, the Seasonal effects toggle, and reduced-motion support are preserved.
No sound or flashing effects are added.

## 1.16.0 - 2026-10-02: Themes, navigation, and radar

**Personalize each display in Settings > Theme.** Choose Modern, Retro, or Retro / Modern
independently of six dark palettes: Phosphor, Arctic, Ember, Lavender, Halloween, and Holidays.
Changes apply immediately and are saved in this browser across reloads. Theme settings work
offline and do not modify the household's saved dashboard layout. Reset theme restores the
rounded Retro / Modern Phosphor default. If browser storage is unavailable, settings report that
the change is session-only.

**Seasonal displays.** Holidays adds snowflakes, gifts, stars, and Christmas trees. Halloween
adds larger drifting ghosts, moons, skulls, corner webs, slowly glowing lanterns, and a
jack-o'-lantern that occasionally appears at changing positions near the middle of the screen.
Decorations never capture taps, use a small fixed number
of particles, and disappear when reduced motion is enabled. A separate Seasonal effects checkbox
turns decorations off without changing the palette.

**A retro-modern default.** Matte charcoal panels, phosphor accents, rounded controls, and
self-hosted Space Mono readings replace the glass-heavy styling. Modern uses sans-serif headings;
Retro uses sharper corners and instrument-style readings. Text and status colors are tested for
AA contrast on each palette's raised surfaces.

**Faster navigation and device search.** Phones have Home, Climate, and Security shortcuts plus
a More drawer containing every section and Settings. The drawer isolates keyboard focus and
supports Escape and Back. Home status collapses on phones. Device search matches labels and
entity IDs, includes clear and empty states, and holds automatic rotation while a query is active.

**More usable precipitation radar.** Playback starts at the newest frame and retains loaded
imagery instead of replacing every tile on each step. Animation waits for buffered frames,
failed tiles show an explicit retry state, and zoom buttons and a time scrubber make storms
easier to inspect. A low or unknown forecast rain probability no longer incorrectly reports
the radar as clear.

## 1.15.0 - 2026-09-28: UI overhaul

**A new look: liquid glass, tuned for reading across a room.** Every panel is now a pane of dark,
lightly frosted glass over a softly lit background, with larger corner radii and one consistent
header, empty, loading and error style on every page. The glass is a finish, not a see-through
effect. Panes are mostly opaque, every piece of text sits on one, and all text colours clear WCAG
AA contrast even over a bright photo backdrop. Disabled buttons now say so with colour rather than
fading out. Older tablets that cannot blur fall back to solid panes automatically, as do devices
set to reduce transparency. Charts share one colour set that stays distinguishable for colour-blind
readers, with a legend and tooltip on each; the network chart no longer uses two y-axes. The
Manrope font is now bundled, so a panel with no internet no longer waits on a font server.

**The panel keeps itself up to date after an outage.** Previously a Wi-Fi blip or a Home Assistant
restart left tiles showing whatever they said before, until each entity happened to change again.
The panel now reloads every state when it reconnects, the backend tells it when its own link to
Home Assistant comes back, and a silent connection is detected and restarted. A banner says when
readings may be stale, and a separate one says when Home Assistant has rejected the backend's
token, which reconnecting cannot fix. Health is re-checked every 30 seconds instead of once at
startup, so Night Mode is no longer stuck disabled if Home Assistant was down when the panel loaded.

**Kiosk behaviour.**
- The page is kept in the address, so a kiosk reload returns to the same page and slide. A manual
  rotation hold also survives a reload.
- The tablet's Back button closes an open sheet instead of leaving the app.
- Sheets close on Escape, keep keyboard focus inside them, and close themselves after two minutes
  of no touch, so a brushed tile no longer parks the panel on a sheet forever.
- Night Mode, Home Assistant updates, photo deletion and the network restart use tap-again-to-confirm
  instead of the browser's confirm dialog, which some kiosk browsers suppress.
- Every control is at least 44px, including the rotation button, slide pagers and thermostat
  steppers. Swiping no longer changes page when the gesture started on a map, chart or scroll row.
- The clock ticks on the minute instead of up to 30 seconds late, and the rotation chip shows a
  live countdown.
- Readings keep their units as written: kWh no longer turns into "KWh".

**Less load on the backend and the flight APIs.** The Maintenance page no longer refetches in a
tight loop while on screen. The service status panel no longer re-probes three services on every
state change. Energy history is cached for 30 minutes instead of refetched on every rotation, and
the header badge and the Flights page now share one flight poller that pauses when the screen is
hidden. Network speed conversions were about 5% low and are fixed.

**Backend hardening.** No login is added: the panel stays open on your LAN by design.
- The service endpoint only accepts the device domains the dashboard uses. Anything else, such as
  a restart or a shell command, is refused.
- The media artwork proxy no longer sends the Home Assistant token to third-party image hosts like
  Spotify's.
- Adding a photo by web address refuses local and private network addresses.
- Photo uploads are size- and pixel-checked before processing, so an oversized image can no longer
  exhaust memory. Processing runs off the main loop, so live updates do not freeze during an
  upload.
- The photo library, dashboard layout and flight quota files are written atomically, and a damaged
  photo index is rebuilt from the files on disk.
- Setting `airlabs_daily_budget` or the energy rate to 0 now takes effect instead of being ignored.
- Flight ETAs are sent as timestamps, so the panel shows them in its own timezone.

## 1.11.0 - 2026-08-23

**Photos now appear behind the dashboard**, on the five pages quiet enough to carry one: Climate,
Security, Appliances, Lights and Scenes. These are the plain tile-grid pages — a handful of cards on
an otherwise empty canvas, so there is real space for a picture to be seen in. Everything else is
deliberately left alone: Insights, Energy, Network, Health, Maintenance and Volvo are wall-to-wall
charts; World, Flights and Weather are full-bleed maps and atmospheres that already fill the screen
with their own imagery; Home carries the moments strip and utility rail on top of its tiles; and the
Photos library page would have a backdrop competing with the thumbnails it exists to show.

One picture per page, and a different one on each — the nth page in the list takes the nth photo in
the library, so a page keeps its own picture rather than every page showing the same one. The
assignment is stable, so a page does not flicker through pictures as the panel rotates, and it
re-reads the library only every fifteen minutes.

The treatment is **cinematic**: the photo stays sharp and recognisable, darkened to 62% with a
diagonal scrim that is heaviest at the top-left where the header and the first tiles sit, plus a
vignette. The darkening is done by a scrim over a full-strength photo rather than by fading the
photo itself, which would turn it into flat grey mush and lose the colour that makes it worth
showing. Two alternative treatments are built and one word apart in `PhotoBackdrop.tsx` — `dim`
(blurred and much darker, reads as texture rather than a picture) and `duotone` (greyscale, tinted
toward the dashboard accent). The backdrop is decoration only: `aria-hidden`, no pointer events, and
it disappears entirely when the library is empty, so a panel with no photos looks exactly as before.

Also fixed, found while testing this with real photographs: processing could make a file **bigger**.
An image that arrives already heavily compressed costs more to re-encode at the default quality than
it did to store originally — five real sample photos all grew by 15–25%. Quality now steps down a
ladder until the stored copy fits within the size that arrived, which turned those same five into
8–12% *savings*.

## 1.10.0 - 2026-08-23

**A Photos page**, for building a personal picture library on the panel. Add pictures from the
device you are holding (file picker or drag-and-drop, several at once) or by pasting a web address.
Where these pictures get *displayed* is still an open question and deliberately not decided here —
this release is the library and the management screen only, so the display choice can be made
without rebuilding any of it. The page is excluded from the unattended page rotation, since a screen
full of upload and delete controls is not something to leave a wall panel sitting on.

**Every picture is processed on the way in** rather than stored as-uploaded. A phone photo is around
4000px and several megabytes; the panel is 1080p-class and will never show more than a fraction of
that. On add, each image is rotated upright per its EXIF orientation (a phone stores a portrait shot
as landscape plus a "rotate me" tag, which an `<img>` ignores and shows sideways), scaled to fit the
panel without ever being enlarged, re-encoded at a visually-lossless quality, and stripped of its
metadata — which is also where the GPS coordinates live, and those have no business being served to
a wall display. A real 3.7 MB, 4032×3024 phone photo comes out at 852 KB and 2048×1536: **78%
smaller**, with nothing visible lost at arm's length.

**A thumbnail is generated alongside** (~40 KB), so the manage screen shows the whole library at
once without pulling down full-size images to draw small tiles. Each one has its own remove button
and arrows to change the running order, and the tile says what the picture cost before and after
processing.

**Tapping the clock** in the top-right now opens World time, matching how the flight banner already
opens Flights — a live value in the header goes to the page it summarises. Two utility-rail cells
were pointed at more useful destinations while in there: Network now opens the Network page rather
than the generic Insights connectivity slide (that page did not exist when the cell was written),
and the tablet battery cell opens Health, which is where battery entities are actually listed.

## 1.9.0 - 2026-08-23

**A pinned flight's progress bar and route map now actually move.** The bug: a flight's progress
fraction needs both airports' coordinates to compute at all, and the local `AIRPORTS` table only
ever covered a handful of fields near home — any destination outside it (Midland, for a Houston
departure; anywhere at all, for most flights) had no coordinates, so the progress bar sat at 0% for
the entire flight regardless of how far it had actually gone. A bundled worldwide airport dataset
(8,700+ fields, generated from OurAirports' public-domain data by `backend/scripts/build_airports_data.py`)
now fills that gap for any airport code a schedule feed hands back. Verified live: a Houston→Midland
flight that was stuck at 0% moved to 92%, then 96%, as it actually approached; a Miami→San Francisco
flight climbed from 42.95% to 43.25% across two ordinary ten-second polls.

**The route map now draws where the aircraft actually flew, not a straight guess.** It previously
interpolated a point along the ideal origin-destination great circle and called that "flown" — a
made-up position, not a fact. It now fetches the aircraft's real historical track (OpenSky's
`/tracks/all`, keyless and already scoped to one flight leg; adsb.lol's per-aircraft trace history as
a fallback, correctly segmented to the current flight by matching the callsign the aircraft actually
transmitted rather than by an aircraft's last "on the ground" sample — traces routinely start already
airborne mid an earlier leg, which the first version of this got wrong). The map now draws three
distinct lines: the idealised great-circle route (faint, always the full origin-to-destination
plan), the real flown track since departure (solid, bold), and a freshly-recomputed great circle from
wherever the aircraft actually is now to the destination — correct even after a real deviation, unlike
re-using the back half of the original plan. The same fix applies to the multi-flight overview map.

**Flight-number resolution is more robust.** A flight sold by one airline and flown by a regional
affiliate under a different callsign (AA3456 flying as ENY3456) is now found by matching the flight
number and checking the candidate is actually airborne on the pinned flight's own corridor, heading
toward its destination — refused rather than guessed at if it fails either check. A genuine codeshare
(a flight number sold by one airline, flown under a completely different number by the operating one)
still cannot be followed live without a schedule key, and the board says so rather than leaving
"Awaiting" unexplained.

A **Maintenance** page addition: pending software/firmware updates, read from Home Assistant's own
`update.*` entities — Home Assistant Core, Supervisor, OS, and anything an integration publishes one
for (ESPHome device firmware, HACS components). Nothing here is guessed or version-compared by this
app; `state == "on"` is Home Assistant's own conclusion that a newer version exists, including
correctly not re-nagging about a version already skipped. Each pending update is its own tile with an
Install button that calls `update.install` directly — installing Home Assistant's own core or
supervisor asks for confirmation first, since that can briefly restart the add-on this dashboard runs
as. An update already in progress shows its live percentage instead of a button, and the page polls
every 10 seconds while one is running rather than its usual 5 minutes.

## 1.8.0 - 2026-08-13

A **Maintenance** page for the things that wear out rather than break — the quiet signals nobody
notices until a filter has been at 0% for a month.

**Consumables**, ranked worst-first as bars. Devices report these in incompatible units: the vacuum
counts down *hours remaining*, the fridge and air purifier report *percent of life left*. Both are
normalised so one panel can rank them against each other. The hour-based percentages are computed
against the manufacturer's service intervals — the vacuum never reports a percentage — and the page
says so rather than passing a derived figure off as a device reading.

This immediately surfaced the fridge's fresh-air and water filters at **0%**, and the vacuum's dust
sensor **31 hours past** its service interval. A negative remainder is reported as overdue rather
than clamped to zero, which would have read as merely "empty".

**Water softener salt** trusts the depth sensor over the tank's own percentage, because on this
install the percentage collapsed from 60% to 0% while the depth reading barely moved (43.5cm →
42.1cm). Trusting it would demand a refill that isn't needed, so the page reports ~32% from depth
and says plainly that the percentage sensor looks miscalibrated instead of hiding the disagreement.
The depth scale is inverted — more centimetres means less salt, since the sensor looks down at it.

**Garage door** shows position, obstruction, limit switches, and the number that actually matters:
opening and closing travel time (12.9s / 10.9s). A door that gradually takes longer to travel has a
spring or roller problem developing. Home Assistant records the value but nothing watches it for
drift, so it is surfaced with a link to its history.

**Appliance wear** gives cycle counts and month-over-month energy. A rise is tinted, a fall is not:
an appliance drawing more power without being used more often usually means a failing door seal.

**Device faults** are pulled to the top of the page. Integrations publish a fan-out of `fault_*`
sensors that are almost always `off` and therefore invisible; when one trips it should be the
loudest thing on screen. One is live here — the Roborock dock's clean-water box.

Also fixed while building this: the dust-sensor consumable had a service interval defined but
matched none of the name hints used to find wear items, so the one genuinely overdue thing on this
install was silently dropped before it could be ranked. Caught by a test, not by eye.

## 1.7.0 - 2026-08-13

Three new pages, and one of them found real faults on day one.

**Health** — a single page answering "does anything need me?", built from signals Home Assistant
already publishes but never draws attention to. On this install it immediately surfaced:

- **Automatic backups had been failing for 81 days.** A backup was attempted every day; the last
  one that *succeeded* was in May. Both sensors read as healthy on their own — the fault only
  exists in the gap between `last_attempted` and `last_successful`, which nothing was comparing.
- A sensor battery at 10%, two refrigerator filters at 0% life, an active Roborock dock problem,
  a door left open, and pending updates including Home Assistant Core itself.

It also detects **stale sensors** — a value that has not moved in far longer than its own cadence.
A lawn-moisture sensor here had been frozen at `0%` for eight days while its sibling updated
normally; Home Assistant flags nothing, because `0` is a valid number. Getting this right needed
two guards: Home Assistant rewrites `last_changed` on hundreds of entities when it restarts, so an
early version read one restart as "110 sensors froze simultaneously" and buried the four findings
that mattered. Restart bursts are now ignored — but only for 36 hours, because a sensor that has
not moved since a restart days ago really has stopped. Batteries and coin-cell voltages are
excluded entirely: sitting at a flat 100% / 3.0V for months is what a healthy one does.

**Entity registry cleanup** — of 836 entities, 217 are `unavailable`, and most are not broken
hardware. Re-pairing a device leaves its old entities behind forever, so `pantry_door_door` is dead
while `kitchen_pantry_door_door` works. Each dead entity is paired with the live one that replaced
it, which is what makes it safe to delete; an entity with **no** live twin might be genuinely broken
or merely asleep, so those are counted separately and never recommended for deletion. Name-based
pairing only applies when the name is unique, so two devices both called something generic can
never cause an unrelated entity to be listed as safe to remove.

**Roborock** — consumable life (filter, brushes, sensors, dock strainer) as progress bars, dock and
maintenance status, lifetime totals, and start/pause/dock/locate controls. Dock faults are called
out rather than buried: this install has a clean-water box needing a refill and a dock reporting
`water_empty`. Consumable intervals are not exposed by Home Assistant, so the percentages are
computed against Roborock's published service intervals and the page says so.

**Volvo** — expanded from a handful of tiles to the ~64 signals the integration actually publishes:
battery and electric range, fuel and range, charging state, odometer and distance-to-service, and a
closures panel covering every door, the hood, tailgate, sunroof and tank lid. It reported the car
unlocked while everything was closed, which is exactly the glance the page is for.

Every card on all three pages opens the underlying entity's detail sheet and history, the same as
tiles elsewhere in the dashboard.

## 1.6.1 - 2026-08-13

The Network page's cards were read-only, unlike tiles everywhere else in the dashboard — they looked
tappable but did nothing. Each one now opens the same entity detail sheet the rest of the app uses,
because each was already fronting a real Home Assistant entity:

- **Download** and **Upload** open their gateway throughput sensors, with the 24-hour history chart
  and now/average/low/high figures.
- **Devices** opens the WAN sensor, whose sheet carries the full network history view.
- **External IP** opens the gateway's IP sensor.
- **Every row in the connected-devices list** opens that client's own `device_tracker`, so you can
  see when a specific phone or laptop has been on the network.

A card whose entity is missing is disabled rather than silently inert, so an unavailable sensor looks
different from a broken button.

## 1.6.0 - 2026-08-13

**Network is now its own page in the sidebar.** The uptime and outage panel added in 1.5.0 was
buried three interactions deep — Home, then the Internet tile, then scrolling inside the sheet — and
was effectively impossible to find. It now has a full-size page alongside Flights and Energy, with
the tile sheet left intact for anyone who liked it there.

The page adds what the empty space below the chart was asking for:

- **Connected devices** — every client the router reports, with IP, hostname and how long it has been
  connected, filterable by name/IP/MAC and sorted numerically by address so `.9` precedes `.10`.
- **Recent activity** — devices joining and leaving, from `device_tracker` history. Home Assistant
  re-reports every tracker at once when it restarts, which looked like forty devices joining
  simultaneously and buried the real comings and goings; those bursts are now filtered out.
- **Router card** — firmware version with an update flag, external IP and its recent changes, WAN
  state, and device counts.
- **A restart button** for the router, behind a confirmation, since a reboot knocks every device off
  for a minute or two.
- **Selectable window** (6h / 24h / 3d / 7d) for all of the above.

**Per-device bandwidth is deliberately absent.** The Netgear integration exposes only two throughput
sensors, both gateway-wide totals, so there is no per-client traffic data to show — the page says so
rather than presenting an invented number.

Also fixed: the router reports `0.0.0.0` while reconnecting, which was being counted as a real
address. One ISP reconnect therefore logged two "IP changes" and displayed an address the connection
was never reachable on. A genuine address change after a reconnect is still reported.

## 1.5.0 - 2026-08-13

The network view showed how fast the internet was, but never whether it had actually been up. It
now tracks outages from the Orbi (CBR750) gateway and reports uptime alongside the speed history.

**Outages are detected from several signals, because no single one sees them all.** The gateway's
own `wan_status` sensor going `off` is the direct answer. Gaps in the throughput sensor's history
catch drops the polled sensor slept through — and, importantly, outages where Home Assistant lost
contact with the router altogether, which no router-reported sensor can witness. External-IP changes
corroborate a WAN session that dropped and reconnected. The same drop seen by two signals a moment
apart is merged, so one outage is counted once.

Verified against real history: a 30-second drop on 13 August at 09:44 was found by the WAN sensor
*and* confirmed by the external IP going `203.0.113.7 → 0.0.0.0 → 203.0.113.7`.

**Every figure says how it was measured, because the honest answer is less precise than it looks.**
The gateway is polled roughly every 30 seconds (measured: median 30.0s, p99 42s), so a shorter drop
can pass between two readings and leave no trace anywhere — the panel reports its own resolution
rather than implying it would have caught a two-second blip. Drops under five seconds are counted
separately as "blips" so a 0.4-second flicker isn't tallied like a twenty-minute failure. Installing
Home Assistant's `ping` integration against an external host would lower that floor, since it is
event-driven rather than polled.

Uptime is measured over the history actually retained, not the window requested. Home Assistant's
recorder keeps far less than a week; asking for seven days and dividing by seven days — when six of
them hold no data — reported **14% uptime on a connection that never dropped**. The panel now states
the observed window ("over 24h observed") so the number can be trusted. Trailing silence is treated
as the end of retained history rather than an outage in progress, which is what produced that
phantom six-day outage.

Connectivity sensors belonging to individual devices are deliberately ignored. A `connectivity`
device_class on a gadget tracks *that gadget's* wifi — a Hatch sound machine briefly dropping off
the network is not an internet outage, and counting it as one would inflate every figure here.

## 1.4.0 - 2026-08-04

The flight screens went blank. The AirLabs allowance had run out, and positions came from OpenSky
alone — whose anonymous tier rate-limits constantly — so there was nothing left to draw. Both halves
of that are now fixed, and neither depends on an API key.

**Positions fall back to three keyless feeds.** When OpenSky returns nothing, the radar and the
tracked flights come from adsb.lol, adsb.fi or airplanes.live, whichever answers first. None needs a
key. They also carry each aircraft's registration and type inline, which saves a separate lookup per
aircraft, and they can answer "which aircraft is flying this callsign" directly — replacing the
whole-planet scan that resolving a pin used to require. Verified with no credentials configured at
all and OpenSky deliberately unreachable: the radar still fills and pinned flights still track.

**Schedules no longer need a key either.** Gate, terminal, baggage claim, delay and live status now
come from a free source, with AirLabs filling anything it misses and cross-checking the rest. Long-
haul routes finally draw properly: a worldwide airport database supplies the coordinates the local
airport table never had, so a Barcelona–Dallas flight gets a real arc and a real percentage instead
of a flat bar.

**A quota cannot be silently drained again.** Every metered call is cached for five minutes and spent
from a persisted daily budget that stops before the cap rather than after it. Polling drops to 30s
for tracked flights and 60s for the radar, and pauses entirely while the dashboard is not on screen.
The status panel reports the feed actually carrying the board and how much allowance is left, rather
than blaming OpenSky while the screen is visibly full of aircraft.

**Every tracked flight on one map.** Rotating through one route at a time never showed two flights
converging on the same airport. The combined view joins the same rotation as one more screen on the
Track page — each route in its own colour with the flight number on the path, landed flights greyed
but still present.

**A landed flight now stays on the board for six hours** instead of thirty minutes. Half an hour
retired flights before anyone looked at them — the gate and baggage claim of an arrival are wanted
after it is on the ground, not only while it is in the air.

**The header banner is now a shortcut.** Tapping a pinned flight opens the tracking map; tapping the
jet overhead opens the radar. The banner and the map both take horizontal swipes to move between
flights, and the dots are tappable for direct selection. Scenes has been dropped from the unattended
rotation — it is a page of buttons to press, not something to watch go by — and stays reachable from
the sidebar and by swipe.

## 1.3.1 - 2026-08-04

Flights that sat on "Awaiting" while they were demonstrably in the air. Three separate causes, all
of which looked identical on screen:

**A flight number is sold by one airline and flown by another.** AA3456 is in the sky transmitting
ENY3456, so a scan for the exact callsign never found it and the pin waited forever. The scan now
also accepts an aircraft broadcasting the same flight number under a different airline's
designator — but only one that is airborne on the corridor between that flight's own scheduled
origin and destination and pointed at the destination. Without a known route to check against, or
for an aircraft that fails any of those, it is refused rather than guessed at: a wrong aircraft on
the map is worse than an honest wait. Verified live against the current sky — AA3656, AA3667 and
AA3915 all track now, through Envoy's callsigns.

**Anonymous OpenSky answers `429 Too many requests`, and that was being read as "no position".** A
tracked flight would flip to "Awaiting" between polls and back again. A rate-limited fetch now falls
back to the aircraft's last known position for a few minutes instead of dropping the flight; a fetch
that succeeds and returns nothing still clears it, because then the aircraft really has stopped
reporting.

**The board was causing its own rate limiting.** Each unresolved pin scanned the entire planet on
every ten-second poll — six pins meant thirty-six full-planet queries a minute. One snapshot is now
shared by the whole board for a cache lifetime.

"Awaiting" also says which of those it is, on the flight's card: no aircraft transmitting that
callsign (with a note that codeshares fly under the operating airline's callsign, and that
`AIRLABS_KEY` follows those), the aircraft known but quiet, or the feed itself not answering — that
last one naming `OPENSKY_CLIENT_ID`/`OPENSKY_CLIENT_SECRET`, which raise the limit. A genuine
codeshare like AA9195, sold by American and flown Hyderabad–Delhi by a partner, still cannot be
followed live without a schedule key, but its route is drawn on the map and the card now says why.

The route map no longer draws an aircraft on the origin when there is no position for it — the
route is shown, without pretending to know where on it the flight is.

## 1.3.0 - 2026-08-03

A tracked flight is now shown on a map. Once both ends of a route have resolved, the top half of
the Track page becomes the route itself: the great circle drawn over real dark map tiles, origin and
destination marked in the dashboard's own accent and warn tones, and the aircraft sitting on the
stretch it has already flown — solid behind it, dashed ahead. The map picks its own zoom to fit the
route, so a hop across Texas and a transpacific leg are both legible, and it follows the great
circle rather than a straight line: a San Francisco–Shanghai flight arcs past the Aleutians and
across the date line the way it actually flies. With several flights pinned the map cycles through
them every 20 seconds, and tapping a card holds it there. The rotating aircraft-icon showcase now
appears only when nothing is being tracked, which is what it was for.

Every pinned flight gets a full card. Previously the first flight got a detail card and the rest got
a one-line row each, so half the board was unreadable; now each card carries the route, progress,
times, delay and telemetry, and they flow into as many columns as the screen allows.

The header's flight banner no longer collides with the clock. It sat in a row that centred it in
whatever space was left over, so it drifted with the length of the page name and, on the Flights and
Weather pages, ran underneath the time. The header is now a three-column grid whose columns cannot
overlap, and the rotation timer beside the clock has a fixed-width label so the banner stops
stepping sideways when it changes between "20s" and "Paused".

The world map's night side is lit. It was a black wash over a daytime photograph; it now shows
NASA's Black Marble — the same globe photographed at night — so night is cities in the dark with a
deep blue dusk over them, against the sunlit Blue Marble on the day side. The boundary between them
is the real terminator, computed from today's solar declination and this minute's subsolar
longitude and blurred into a twilight band, so the August Arctic stays lit around the clock and
Antarctica stays dark.

Route endpoints now travel with their coordinates (`fromLat`/`fromLon`/`toLat`/`toLon` on
`GET /api/flights/track`), which is what the map draws from. Covered by new tests on both sides:
the route payload including half-resolved routes and airports with no coordinates, and on the
frontend the projection, the great-circle arc, date-line unwrapping, and that every tracked flight
renders a card.

## 1.2.5 - 2026-08-03

Tracking a flight now lasts until the flight actually concludes. Two things were cutting it short: a
schedule feed reporting the *previous* leg of the same flight number as "landed" retired a flight
that had only just taken off, and a hex address resolved from a stale scan — callsigns get reused
day to day — left the pin stuck waiting on an aircraft that was never going to appear. A live
airborne aircraft now outranks the schedule, a hex that stops reporting is re-resolved, and a gap in
OpenSky coverage no longer counts against a flight that has been seen flying. A landed flight
lingers for half an hour instead of ten minutes.

Several flights can be tracked at once — up to six — and the top banner rotates through all of them
alongside whatever passenger jet is overhead, a dot per slot showing where it is in the cycle. The
Track page lists everything pinned with its route and status, each row with its own remove button,
and the old Stop button is now "Clear all". Pinning adds to the board instead of replacing it, and
the input clears so flights can be added one after another.

The airline logo moved out of the cramped identity row into its own panel on the right of the
banner, roughly four times the size and on a lighter backing so dark or transparent artwork still
reads.

Backed by new tests on both sides: pin expiry rules, board capacity and eviction, and per-flight
un-pinning on the backend; banner rotation, the slot indicator and logo placement on the frontend.

## 1.2.4 - 2026-08-03

The top-bar aircraft silhouette renders again. It was drawn with a CSS mask, and a mask that cannot
load its image degrades silently to a solid coloured block — which is what the header had been
showing. The artwork is now inlined as real SVG, so there is no asset URL left to fail behind Home
Assistant's ingress path. `a350.svg` shipped as a saved 404 page rather than a drawing and has been
dropped; A350s now use the A330 twin-widebody profile. A pinned flight and an overhead one share the
same silhouette lookup, so both draw the aircraft that is actually flying.

A tracked flight now states whether it will land when it said it would: "Arrives 18:40" with "On
time" in green, a small slip in amber, and a real delay in red as "45 min late". With no schedule to
go on it falls back to the live time-to-run from ground speed.

The frontend has a test suite now (`npm test`, Vitest + Testing Library). It covers the type-to-
silhouette mapping, the arrival verdict thresholds, and — so this class of bug cannot return — a
check that every bundled aircraft asset is real drawable geometry rather than an error page.

## 1.2.3 - 2026-08-03

Top-bar flight banner: aircraft silhouette is now larger and brighter (dominant), and the aircraft
type string is no longer shown — the silhouette itself communicates the type visually.

## 1.2.2 - 2026-08-03

Layout cleanup across the wall display and a new Track page. The stray border around the screen is
gone, scrollbars are hidden, and the Insights, Weather, Energy and Flights views no longer overlap
their header or overflow the viewport. Volvo was rebuilt around exception-only status chips with
full-height charts. World time gives the clock column enough room that city names stop truncating,
and the night shading is deeper. The Flights radar scope fills its panel again, and the Track page
now splits in half: a rotating widebody showcase (747, A380, 777, 787, A330, A340, 767, MD-11) over
a radar-style stage above the flight-number form. Aircraft artwork uses the free SVG icon set from
ADS-B Radar for macOS (https://adsb-radar.com).
and the top-bar flight badge now uses the same ADS-B Radar icon pack as the Track showcase, and the
route/type data can fall back to ADS-B DB's combined aircraft endpoint for better accuracy. The Track
page now splits in half: a rotating widebody showcase (747, A380, 777, 787, A330, A340, 767, MD-11)
over a radar-style stage above the flight-number form, and the showcase can be swiped manually.

## 1.2.1 - 2026-08-03

World time map enhanced for wall-mounted viewing. Removed the instructional text overlay to reclaim
vertical space; the map now fills most of the viewport for easier exploration. Satellite imagery
contrast and saturation were increased to improve legibility from across the room. The day/night
gradient remains prominent to quickly identify active hours at a glance.

## 1.2.0 - 2026-08-02

Header rebuilt around the flight. The banner is now the centrepiece: a large horizontal aircraft
silhouette, airline logo, callsign, type and distance, with origin/destination kept small. Captions
were replaced by symbols — a locate mark for whatever is overhead, a crosshair for a pinned flight —
so the words go to the flight rather than to labelling the mode. A pinned flight also shows how far
along the route it is, its ETA, and a delay chip that reads green on time, amber for a slip, red for
a real delay (an unknown delay stays neutral rather than claiming good news).

To free that space, the activity log and rotation timer moved to the far left beside the page title
and shrank, and the connection indicator is now a single icon with a corner count instead of a
word.

## 1.1.1 - 2026-08-02

Fixes the header aircraft badge never appearing. The shared home-coordinates helper picked the
first *entity that existed* rather than the first one with usable coordinates — and on this install
`weather.forecast_home` is present but publishes no latitude, so the lookup stopped there and
returned "no home location" even though `zone.home` had them. With no coordinates the badge never
queried for nearby aircraft and rendered nothing at all. It now tests each candidate for real
coordinates and falls through, so the badge shows on every page. The same helper backs the service
panel's weather check, which had been reporting Weather as unconfigured for the same reason.

## 1.1.0 - 2026-08-02

**Service status panel.** The connection indicator in the header is now a button. Tap it and it
expands into a card listing every service the dashboard depends on — Home Assistant, flight
positions, flight schedules, weather, rain radar — each with its real state and, when something is
wrong, the specific thing to do about it. This exists because of the 1.0.2 bug: the flight board
degrades to an empty list whether the sky is quiet, a key is missing, or OpenSky is rate-limiting,
and there was no way to tell those apart from the screen. Now there is.

**Aircraft badge in the header.** The slot between the page title and the clock now shows the
nearest *airliner* overhead — an aircraft silhouette picked from its type (twinjet, widebody,
four-engine, regional, turboprop, business jet), the airline's logo, callsign, and origin →
destination. Light aircraft, helicopters and business jets are filtered out; the local airfield
is a training field, so without that filter this would show a Cessna doing circuits most of the
day. When a flight is pinned from the Flights page, the badge alternates between the pinned flight
and the nearest one every 30 seconds, labelled so the two are never confused.

**Automatic entity discovery is live.** Home Assistant's entity/device/area registries are now
read over the WebSocket API, which is the only place `entity_category`, `area_id` and
`disabled_by` exist. New devices are classified into a section, tile kind and icon, and offered in
a **New devices** tray in Configure — suggest-and-confirm, never a silent auto-add, since a wrong
tile on a wall display is worse than one placed by hand. Dismissals persist. A dry run over this
household's real 833 live entities: 621 correctly ignored as diagnostic/config noise, 5 proposed,
86 flagged for review. Two rules came directly out of that run — companion-app phone telemetry
(step counts, SSID, storage) is skipped by recognising devices that own a `device_tracker`, and
helper domains (`input_*`, `timer`, `notify`, `calendar`) never earn a tile.

**Visual redesign.** A calmer, warmer palette replaces the neon-cyan-and-glow treatment: one
restrained accent used sparingly instead of as system-wide decoration, the technical grid
background removed, gradient bezels and glow shadows dropped, and ALL-CAPS tracking pulled back to
the few tiny labels where it earns its place. Also fixed a real contrast bug — the active tile icon
was rendering dark-on-dark and was effectively invisible.

**Louder, clearer state alerts.** State-change toasts are substantially bigger and now colour-coded
by meaning across every domain: red when something opened, turned on or unlocked; green when it
closed, turned off or locked. Colour is carried by three agreeing signals (edge, filled icon chip,
tinted surface) so it survives the after-sunset auto-dim. The activity log uses the same language.

**Rotation resumes by itself.** Interacting with the dashboard pauses page rotation so the page
being used doesn't slide away — but that pause now expires after 90 seconds, so a wall panel
doesn't sit on one page forever because somebody brushed past it. Pressing the rotation button is
still a deliberate, indefinite hold. Rotation also no longer advances behind an open sheet.

## 1.0.2 - 2026-08-02

**The actual Flights fix.** The 1.0.1 diagnostic logging paid off immediately:

```
[addon_entrypoint] failed to read/parse /data/options.json: [Errno 13] Permission denied
```

The container has run as a non-root user (`USER 10001:10001` in the Dockerfile) since the
OpenSky/AirLabs Configuration-tab fields were added. Supervisor writes `/data/options.json`
world-unreadable (root-only) because it can hold secrets — this add-on's own client secret and
API key among them — so that non-root user could never read it. `addon_entrypoint.py` failed
silently (by design, for native/Compose runs where the file legitimately doesn't exist) and the
add-on has been running with those options unset since they were introduced, regardless of what
was ever filled in and saved on the Configuration tab. It only presented as "Flights broke" now
because OpenSky's free anonymous tier — which is what every request was actually landing on —
finally hit its rate limit.

Removed the non-root `USER` from the Dockerfile; Home Assistant add-ons default to running as
root precisely because Supervisor's mounts assume it. Update to this version, restart, and
`opensky.configured` should read `true`.

## 1.0.1 - 2026-08-02

Diagnostic-only release for the Flights section reporting `opensky.configured: false` even with
`opensky_client_id`/`opensky_client_secret` visibly filled in on the Configuration tab and saved.
`backend/addon_entrypoint.py` now prints, on every startup (visible in the add-on's **Log** tab):
which keys `/data/options.json` actually contains, which env vars it derived and applied, and
which configured options came through empty/falsy despite being present. This doesn't fix
anything by itself — it's what's needed to see *why* the values aren't reaching the container
before changing the option-loading logic further.

## 1.0.0 - 2026-08-02

First tracked release notes; the add-on has shipped for a while but this is the first version to
carry a changelog. Highlights:

- **World time**: fixed the per-city forecast sheet coming up empty for zones that hit local
  midnight while other zones are mid-afternoon (an `hourCycle: 'h23'` quirk on some WebViews
  formats midnight as "24" instead of "0"). The home clock card now reads the home's own name instead of
  the generic "Home".
- **Weather radar**: the precipitation layer was silently requesting a zoom level RainViewer
  doesn't serve, so every tile came back as a "Zoom Level Not Supported" placeholder image instead
  of rain. It now fetches at a zoom RainViewer actually supports and scales that layer to line up
  with the basemap. The basemap also switched to retina (`@2x`) tiles, so city-name labels are
  legible instead of blurry.
- **Security and other wall-display tiles**: the tile icon was a fixed pixel size while the value
  text scaled with viewport width, so a section with few tiles (Security, in particular) ended up
  with an oversized reading next to a tiny icon. Icon sizing now scales in step with the text.
- **New Volvo page**: a dedicated section that scans for any `volvo.*`-named entity Home Assistant
  exposes (battery, range, odometer, lock state, and more) and lays them out with 24-hour battery
  and range history charts, the same zero-config pattern already used by Energy and presence.
- **Backend**: the Home Assistant API client was capped at a single HTTP connection, serializing
  every concurrent request from the dashboard through one socket; raised to a real connection pool.
  External upstream calls (weather, flights) previously opened a brand-new HTTP client — and paid
  a fresh TCP/TLS handshake — on every single request; they now share one keep-alive client.

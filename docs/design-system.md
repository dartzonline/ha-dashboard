# Design system: Residence (2.0)

Home Panel is drawn as a quiet instrument on the wall: cool mist by day, petrol-black by night, one
typeface (Manrope) at every size, tabular numerals for readings and matte panes with soft shadows.
Two colours carry meaning. **Petrol** (`--accent`) marks where you are and what you can press.
**Amber** (`--glow-warm`, ink `--lamp-ink`) means a thing is on, and is used for nothing else.
Labels are in sentence case (`--label-case`); only the retro styles capitalise them.
There is no blur and no glow on text. Everything below lives in
`frontend/src/index.css` (tokens, primitives), `frontend/src/theme.ts` (palettes, Day surfaces,
preferences), `frontend/src/theme.css` (the older styles), `frontend/src/App.css` (the shell) and
`frontend/src/ui/` (shared components).

## Building a new page

Use `PageFrame` for the heading (a title equal to the section's name is not drawn twice: the status bar already
shows it, so only the meta and actions appear, on one slim line), `GlassCard` (or any element with `.glass`) for cards, and the
tokens below for everything else. Plain `<input>`, `<select>` and `<textarea>` already get the
field look. Use `.btn` / `.btn-primary` / `.btn-danger` for buttons, `.chip` for small labels and
filters, `.eyebrow` for a small label, and `.reading` on a number. A page built this way
picks up Day, evening and the older styles with no extra CSS.

## Shell

- **Left rail** (`.app-rail`, `aria-label="Quick navigation"`): Home, Lights, Climate, Security,
  Hatch, Energy and Weather as icon-over-label keys (`RAIL_SECTIONS` in `App.tsx`), with More at
  the foot. It is off by default. On a phone it becomes a bottom dock with the first three and More.
- **Menu** (`.sidebar`): every section at once in the four groups of `navGroups.ts`, with the
  activity log and Settings in its header. Add a new section to a group there; one that is missing
  joins the last column.
- **Status bar** (`.topbar`): share, the home mode chip (`.mode-chip`), page title and date
  on the left; the flight banner centred; then the **status tray**, connection,
  rotation ring and clock on the right. Home hides the status-bar clock because its launcher shows
  the time large.
- **Status tray** (`<div className="status-tray">` in `App.tsx`, inside `.clock-block`): the slot
  for shell-wide indicators. It holds the inbox bell (`InboxButton`) and the PIN padlock
  (`PanelLockButton`); mount further indicators as its children.
  Buttons inside it get the round icon-key look automatically (also `.inbox-button`). Put a count
  in `.inbox-badge` or `.tray-badge`. The tray takes no space when it is empty.
- **Home launcher** (`HomeLauncher.tsx`): greeting, large time and the home mode; four glance cards
  (weather, security, energy this month, who's home); then the house's spaces; then the house review
  beside what needs attention. It fills the screen; Controls and Devices are its other two screens.
- **Tiles**: switches, locks and doors lead with the device's name; numeric sensors with the
  reading. A section that fits one screen may use rows up to twice the usual height (`is-roomy`).
- **Den display** (`src/echoDen/`): a separate small page for an Echo Show with its own stylesheet,
  sized from the screen. Avoid `color-mix`, `:has` and container queries there.

## Theme settings

Settings > Theme has three groups. **Style**: Residence (default), Modern, Retro, Retro / Modern.
**Light**: Follow the sun (default), Always day, Always evening. **Palette** (the evening colours):
Residence (default), Phosphor, Arctic, Ember, Lavender, plus Halloween, Fall and Holidays, which
also follow the seasons when that is on.

Follow the sun reads `sun.sun`: above the horizon shows the Day surfaces (`DAY_TOKENS` in
`theme.ts`, one linen set for every palette), below it the palette. Until Home Assistant reports
the sun, 7:00 to 19:00 local counts as day. `<html data-appearance="day|night">` says which is
showing.

Preferences are stored per browser under `home-panel.theme.v2`. A 1.x preference (`v1`) is read
once: its effects, seasons and keep-awake carry over, and style and palette start on Residence.

| Role | Day | Evening |
|---|---|---|
| Canvas | `#dfe6e6` | `#0d1415` |
| Panes | `#fafcfc` | `#182224` |
| Raised | `#e9efef` | `#223033` |
| Text | `#16211f` | `#e8f0ef` |
| Muted | `#4c5c5c` | `#abbcbc` |
| Accent | `#1f6168` | `#86c5c6` |
| Lamplight (decorative) | `#f2b866` | `#f2b866` |

## Readability comes first

This is a wall dashboard read from across a room.

- Panes and canvas are opaque. No `backdrop-filter` anywhere in the shell. The `.glass` names are
  kept as the API and draw matte panes with a hairline edge and a soft shadow.
- Text never sits directly on a map, a weather scene or a photo. On photo-backdrop pages the page
  heading and status bar take the strong pane.
- Body text holds 4.5:1 and large numerals 3:1 on every pane in both Day and evening (checked in
  `theme.test.ts` for the evening palettes and by hand for Day: muted 6.4:1, accent 4.8:1 on the
  raised pane). `--muted-2` is for tertiary hints only.
- Never fade text with opacity. Pick a token instead. Disabled buttons drop to `--muted` on a
  plain raised pane.
- State is shown with colour plus an icon or a word. A lit lamp warms its card (`--glow-warm`
  layer faded in with opacity), active devices take a brass disc, hazards a red edge and word.
- Touch targets are at least `--tap` (44px). Seasonal and weather effects stay behind content.
- Type does not scale with viewport width: 17px root on handhelds, 20px on larger displays.

## Tokens

| Group | Tokens | Notes |
|---|---|---|
| Canvas and ink | `--canvas`, `--canvas-2`, `--text`, `--text-strong`, `--muted`, `--muted-2` | |
| Surfaces | `--surface`, `--surface-raised`, `--glass-bg`, `--glass-bg-strong`, `--border`, `--border-strong`, `--hairline` | |
| Elevation | `--elev-0` to `--elev-3`, `--shadow-rgb` | Warm brown shadows by day, black at night. Cards `--elev-1`, hover `--elev-2`, sheets `--elev-3` |
| Accent | `--accent`, `--accent-strong`, `--accent-soft`, `--accent-ink`, `--glow-warm` | Selection, current page, primary action only. `--glow-warm` is decorative |
| Status | `--good`, `--warn`, `--danger` plus `-soft` and `-ink` | Darker by day. Never chart series |
| Chart | `--chart-1` to `--chart-6`, `--chart-grid`, `--chart-axis`, `--chart-ink`, `--spark` | Tile sparklines use `--spark` (brass) |
| Radius | `--r-xs` 6, `--r-sm` 12, `--r-md` 18, `--r-lg` 24, `--r-xl` 32, `--r-pill` | Fields `--r-sm`, cards `--r-lg`, sheets `--r-xl` |
| Spacing | `--space-1` 4 to `--space-7` 48, `--gap` 14 | 4px rhythm |
| Type | `--text-2xs` to `--text-display`, `--tracking-label` | Rem of the root |
| Faces | `--serif` (headings), `--sans` (Manrope, UI), `--code`, `--display-font`, `--label-font`, `--mono` | Serif is a system stack (Iowan Old Style, Palatino, Noto Serif, Georgia), so nothing is downloaded. `--mono` is the sans in Residence and Space Mono in Retro |
| Motion | `--dur-fast` 120ms, `--dur-base` 220ms, `--dur-slow` 420ms, `--ease`, `--ease-standard` | Animate transform and opacity only. Reduced motion stops all of it |
| Focus | `--focus`, `--focus-ring` | 3px brass outline, offset 3px |
| Shell | `--rail-w`, `--tap` | |

Lucide icons are drawn at a 1.7 stroke (`svg.lucide`) to sit with the serif.

## Primitives

- `.glass` a card. `.glass-strong` a more opaque pane for sheets and text-heavy cards. `.glass-pill`
  chips. `.glass-inset` a recessed well (sliders, segmented tracks).
- `.tone-accent|good|warn|danger` tints a pane.
- `.btn`, `.btn-primary`, `.btn-danger`, `.chip`, `.eyebrow`, `.reading`.
- `.on-glass-text` adds a hairline text shadow for copy over a photo (none by day).
- `TabPager`: a recessed pill track with the selected tab raised on it.
- Sheets (`.detail-sheet`, `.mode-sheet`, `.discovery-prompt`): strong pane, `--r-xl`, `--elev-3`,
  serif title, quiet pill actions with one filled primary.

## Shared components (`frontend/src/ui/`)

- `PageFrame` the page heading: spaced eyebrow, serif title, icon disc, meta and actions, one
  hairline beneath.
- `GlassCard` a card with the shared radius and shadow.
- `EmptyState`, `LoadingState`, `InlineError` the three data states.
- `useDialog({ onClose, idleMs })` for every sheet: Escape closes, focus moves in and back out,
  Tab cycles inside, the background becomes inert, and the sheet auto-closes after idle time.
  Elements that should go inert behind a sheet carry `data-dialog-background`.
- `useTwoTapConfirm()` first tap arms, second confirms. Replaces `window.confirm`.
- `useBackToClose` closes sheets with the tablet's Back button.
- `useMediaQuery(query)` for layout decisions that CSS alone cannot make.
- `chartTheme.ts` and `chartKit.tsx` hold the chart presets. Use them for every new chart.
- `tablist.ts` `tabListKeyHandler` gives any `role="tablist"` arrow-key navigation.

### Pictures that show state

`DeviceStage` holds a picture, a light behind it and the words beside it. The drawings in `DeviceArt`
stand in until the household adds its own photo.

- No light means nothing to report. Red: open or faulty. Amber: check it. Green: working or ready.
  Blue: running or cooling. Orange: heating. `lamp` is for lights that are on.
- The words always say what the light says. A light on its own is never the message.
- Something under way breathes (`active`); a device that is not reporting is dimmed (`asleep`).
- `layout="column"` puts the picture beside a tile grid. Use it with `has-stage` on the page.

## URL state

Phones have three primary destinations and a More control in the bottom dock; wall panels have the left rail. More opens all configured sections
and configuration in a modal drawer with focus isolation, Escape and Back handling. Secondary
Home status readings collapse on phones; the attention summary remains visible. Device search
matches labels and entity IDs within the current section, resets on manual section navigation,
and holds automatic rotation while a query is present.

The page lives in the hash: `#/<section>` or `#/<section>/<n>`, where `n` is the 1-based slide for
Insights, Weather and Flights. Section and slide changes, including rotation ticks, replace the
history entry rather than adding one. A manual rotation hold is kept in `sessionStorage` under
`hc.rotationHeld`, so it survives a kiosk reload.

## Rules of thumb

- Charts: thin marks, 2px lines, no dual axes, grid in `--chart-grid`, labels in `--chart-ink`.
  Series colours come from `--chart-n` in order. Legends for two or more series.
- Swipe navigation ignores anything inside `[data-swipe-ignore]`. Put it on maps, chart
  containers, horizontal scroll rows and anything with its own gesture.
- Units are never capitalised by CSS. Word states are sentence-cased in code.
- No CSS multi-column layouts (`columns`, `column-count`): one ran the tablet browser out of memory
  (`layoutGuard.test.ts`). Use grid.

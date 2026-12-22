import {
  OCCASION_IDS, occasionForDate, SEASON_SLOTS, seasonSlotForDate,
  type OccasionId, type SeasonSlot,
} from './seasons'

/** v2 since 2.0: everyone lands on the new Residence look once, keeping their other choices. */
export const THEME_STORAGE_KEY = 'home-panel.theme.v2'
const LEGACY_THEME_STORAGE_KEY = 'home-panel.theme.v1'
export const themeStyles = ['residence', 'modern', 'retro', 'hybrid'] as const
export type ThemeStyle = typeof themeStyles[number]

export const themePalettes = {
  /* Residence: the 2.0 default. These are its evening (night) values; by day it uses DAY_TOKENS. */
  residence: { label: 'Residence', canvas: '#0d1415', canvas2: '#121b1d', panel: '#182224', raised: '#223033', strong: '#111a1c', text: '#e8f0ef', muted: '#abbcbc', muted2: '#93a6a6', border: '#2a393c', edge: '#5a6d70', accent: '#86c5c6', highlight: '#b9e2e1', ink: '#08201f' },
  winter: { label: 'Winter', canvas: '#11161c', canvas2: '#1a222b', panel: '#1e2731', raised: '#283340', strong: '#151c23', text: '#eef4f8', muted: '#bfccd8', muted2: '#a6b7c7', border: '#3e4d5e', edge: '#6f849c', accent: '#9bc7e8', highlight: '#c6e0f4', ink: '#10202e' },
  spring: { label: 'Spring', canvas: '#121814', canvas2: '#1a241d', panel: '#1f2a22', raised: '#2a382e', strong: '#161e18', text: '#eff5f0', muted: '#c2d3c6', muted2: '#a8bead', border: '#415646', edge: '#75917c', accent: '#9cd8ac', highlight: '#c5ebd0', ink: '#122618' },
  ugadi: { label: 'Ugadi', canvas: '#131912', canvas2: '#1d261a', panel: '#222d1f', raised: '#2d3b29', strong: '#171f15', text: '#f6f2e6', muted: '#d2ccb8', muted2: '#b9b49e', border: '#4a5a42', edge: '#819474', accent: '#f0c059', highlight: '#fae09a', ink: '#291d06' },
  summer: { label: 'Summer', canvas: '#181412', canvas2: '#241e1a', panel: '#2a221d', raised: '#382d26', strong: '#1e1916', text: '#f8f1e8', muted: '#d9c7b6', muted2: '#c2ad9a', border: '#5c493d', edge: '#967c6b', accent: '#f2b168', highlight: '#fad4a2', ink: '#2c1706' },
  july4: { label: 'July 4th', canvas: '#101522', canvas2: '#182034', panel: '#1d273d', raised: '#27334e', strong: '#141b2c', text: '#f2f4f8', muted: '#c2cbe0', muted2: '#a7b4cf', border: '#435275', edge: '#7689b3', accent: '#e8bc6b', highlight: '#f7d99c', ink: '#261a06' },
  'india-day': { label: 'India Independence', canvas: '#111621', canvas2: '#1a2232', panel: '#1f283b', raised: '#2a354d', strong: '#151b29', text: '#f5f4f0', muted: '#c6cde0', muted2: '#aab5cf', border: '#455475', edge: '#7a8db5', accent: '#f59e4c', highlight: '#ffc68a', ink: '#2b1504' },
  halloween: { label: 'Halloween', canvas: '#17121b', canvas2: '#241b2b', panel: '#291f30', raised: '#382b3f', strong: '#1e1624', text: '#f5ecdf', muted: '#d3c0d5', muted2: '#bca6c4', border: '#665070', edge: '#a38baa', accent: '#ffb36b', highlight: '#ffd4a3', ink: '#301c0d' },
  fall: { label: 'Fall', canvas: '#120e0b', canvas2: '#1c1611', panel: '#211913', raised: '#2e231b', strong: '#18120e', text: '#fbf3e8', muted: '#e6d3bf', muted2: '#d0b79e', border: '#55402f', edge: '#a9886b', accent: '#f58a2e', highlight: '#ffc792', ink: '#2a1204' },
  diwali: { label: 'Diwali', canvas: '#1a1117', canvas2: '#271922', panel: '#2d1d27', raised: '#3b2733', strong: '#20151c', text: '#f8f0e8', muted: '#dcc5d0', muted2: '#c6abb8', border: '#614252', edge: '#997084', accent: '#f6c358', highlight: '#fce09b', ink: '#2b1c05' },
  holidays: { label: 'Holidays', canvas: '#101b18', canvas2: '#182b24', panel: '#1e3028', raised: '#2a3c32', strong: '#14251e', text: '#f4f1e7', muted: '#c6d3c9', muted2: '#a8beb0', border: '#4f6858', edge: '#8cab95', accent: '#f1b5b9', highlight: '#ffdadc', ink: '#30171c' },
  phosphor: { label: 'Phosphor', canvas: '#101413', canvas2: '#19201d', panel: '#1d2521', raised: '#2d3831', strong: '#151c18', text: '#edf2df', muted: '#b8c5b8', muted2: '#98aa9b', border: '#46554a', edge: '#81927f', accent: '#d0e779', highlight: '#e2efac', ink: '#17200d' },
  arctic: { label: 'Arctic', canvas: '#111719', canvas2: '#1a2327', panel: '#202b30', raised: '#303c42', strong: '#172024', text: '#e9f3f5', muted: '#bccdd1', muted2: '#a4b8bd', border: '#4a5e65', edge: '#829ca4', accent: '#7bd9e5', highlight: '#b5eef4', ink: '#102529' },
  ember: { label: 'Ember', canvas: '#191414', canvas2: '#241c1c', panel: '#2b2222', raised: '#3c3030', strong: '#201919', text: '#f8eeea', muted: '#d2bfba', muted2: '#bba5a0', border: '#654e4b', edge: '#a58b83', accent: '#f3a18e', highlight: '#ffd0ba', ink: '#301915' },
  lavender: { label: 'Lavender', canvas: '#192a51', canvas2: '#292d52', panel: '#242d48', raised: '#3c354f', strong: '#19223e', text: '#f5e6e8', muted: '#d5c6e0', muted2: '#aaa1c8', border: '#675776', edge: '#aaa1c8', accent: '#aaa1c8', highlight: '#d5c6e0', ink: '#192a51' },
} as const

export type ThemePalette = keyof typeof themePalettes
export const EVERYDAY_PALETTES: readonly ThemePalette[] = ['residence', 'phosphor', 'arctic', 'ember', 'lavender']
export const SEASONAL_PALETTES: readonly ThemePalette[] = ['winter', 'spring', 'summer', 'fall', 'ugadi', 'july4', 'india-day', 'halloween', 'diwali', 'holidays']

export const effectIntensities = ['light', 'medium', 'blizzard'] as const
export type EffectIntensity = typeof effectIntensities[number]
/** Dark, the linen Day look, or Auto: Day while `sun.sun` is above the horizon. */
export const appearances = ['auto', 'day', 'night'] as const
export type Appearance = typeof appearances[number]

/**
 * The Day surfaces: pale mist panes on a cooler, deeper mist, ink text and a petrol accent. Neutral
 * on purpose, so the amber of a lamp that is on is the warmest thing on the page. Seasonal and
 * occasion palettes layer subtle, high-contrast tints over these surfaces via DAY_PALETTES.
 */
export const DAY_TOKENS = {
  canvas: '#dfe6e6', 'canvas-2': '#eaefef',
  surface: '#fafcfc', 'surface-solid': '#fafcfc', 'surface-raised': '#e9efef',
  'glass-bg': '#fafcfc', 'glass-bg-strong': '#ffffff', 'glass-border': '#d3dddd',
  text: '#16211f', 'text-strong': '#0b1413', muted: '#4c5c5c', 'muted-2': '#586868',
  border: '#d3dddd', 'border-strong': '#b0bfc0',
  accent: '#1f6168', 'accent-strong': '#14474d', 'accent-ink': '#f6fcfc',
  'accent-soft': 'color-mix(in srgb, #1f6168 11%, transparent)',
  good: '#23694a', 'good-ink': '#f6fcfc', 'good-soft': 'color-mix(in srgb, #23694a 12%, transparent)',
  warn: '#85530c', 'warn-ink': '#fffaf3', 'warn-soft': 'color-mix(in srgb, #85530c 12%, transparent)',
  danger: '#a8352e', 'danger-ink': '#fffaf8', 'danger-soft': 'color-mix(in srgb, #a8352e 11%, transparent)',
  'chart-grid': 'color-mix(in srgb, #4c5c5c 14%, transparent)',
  'chart-axis': 'color-mix(in srgb, #4c5c5c 30%, transparent)',
  'shadow-rgb': '24 44 46',
} as const

export const DAY_PALETTES: Partial<Record<ThemePalette, Partial<Record<keyof typeof DAY_TOKENS, string>>>> = {
  holidays: {
    canvas: '#e7ece8', 'canvas-2': '#eff4f0',
    surface: '#f9fbf9', 'surface-solid': '#f9fbf9', 'surface-raised': '#ebf1ec',
    'glass-bg': '#f9fbf9', 'glass-bg-strong': '#fcfdfc', 'glass-border': '#d6e0d8',
    border: '#d6e0d8', 'border-strong': '#b4c5b8',
    accent: '#245c43', 'accent-strong': '#194230',
    'accent-soft': 'color-mix(in srgb, #245c43 11%, transparent)',
  },
  fall: {
    canvas: '#ede4d8', 'canvas-2': '#f5ede2',
    surface: '#fcf8f2', 'surface-solid': '#fcf8f2', 'surface-raised': '#f2e8da',
    'glass-bg': '#fcf8f2', 'glass-bg-strong': '#fffcf8', 'glass-border': '#e3d5c3',
    border: '#e3d5c3', 'border-strong': '#c8b49b',
    accent: '#9b461a', 'accent-strong': '#783410',
    'accent-soft': 'color-mix(in srgb, #9b461a 11%, transparent)',
  },
  halloween: {
    canvas: '#eae5ec', 'canvas-2': '#f2edf4',
    surface: '#faf8fb', 'surface-solid': '#faf8fb', 'surface-raised': '#efeaf2',
    'glass-bg': '#faf8fb', 'glass-bg-strong': '#fdfcfe', 'glass-border': '#ddd4e2',
    border: '#ddd4e2', 'border-strong': '#c0b2c8',
    accent: '#6b3278', 'accent-strong': '#4f2259',
    'accent-soft': 'color-mix(in srgb, #6b3278 11%, transparent)',
  },
  winter: {
    canvas: '#e7ecf1', 'canvas-2': '#eff3f7',
    surface: '#f8fafc', 'surface-solid': '#f8fafc', 'surface-raised': '#ebf0f5',
    'glass-bg': '#f8fafc', 'glass-bg-strong': '#fcfdff', 'glass-border': '#d5dfe8',
    border: '#d5dfe8', 'border-strong': '#b3c3d1',
    accent: '#2c587c', 'accent-strong': '#1e3f5b',
    'accent-soft': 'color-mix(in srgb, #2c587c 11%, transparent)',
  },
  spring: {
    canvas: '#e8eee7', 'canvas-2': '#f1f5f0',
    surface: '#fafcf9', 'surface-solid': '#fafcf9', 'surface-raised': '#edf3ec',
    'glass-bg': '#fafcf9', 'glass-bg-strong': '#fdfefd', 'glass-border': '#d7e2d5',
    border: '#d7e2d5', 'border-strong': '#b5c7b2',
    accent: '#2d6a4c', 'accent-strong': '#1f4e37',
    'accent-soft': 'color-mix(in srgb, #2d6a4c 11%, transparent)',
  },
  ugadi: {
    canvas: '#efe7d8', 'canvas-2': '#f6f0e4',
    surface: '#fdfaf3', 'surface-solid': '#fdfaf3', 'surface-raised': '#f3ead9',
    'glass-bg': '#fdfaf3', 'glass-bg-strong': '#fffdf8', 'glass-border': '#e5d8be',
    border: '#e5d8be', 'border-strong': '#c9b793',
    accent: '#8c5a0e', 'accent-strong': '#6b4308',
    'accent-soft': 'color-mix(in srgb, #8c5a0e 12%, transparent)',
  },
  summer: {
    canvas: '#efe8dd', 'canvas-2': '#f7f1e7',
    surface: '#fdfaf5', 'surface-solid': '#fdfaf5', 'surface-raised': '#f3eae0',
    'glass-bg': '#fdfaf5', 'glass-bg-strong': '#fffdf9', 'glass-border': '#e5d8c8',
    border: '#e5d8c8', 'border-strong': '#cbb8a1',
    accent: '#9d4a28', 'accent-strong': '#7a371c',
    'accent-soft': 'color-mix(in srgb, #9d4a28 11%, transparent)',
  },
  july4: {
    canvas: '#e8ebf2', 'canvas-2': '#f0f3f8',
    surface: '#f9fafd', 'surface-solid': '#f9fafd', 'surface-raised': '#ebeff6',
    'glass-bg': '#f9fafd', 'glass-bg-strong': '#fcfdff', 'glass-border': '#d5dce9',
    border: '#d5dce9', 'border-strong': '#b2bfd6',
    accent: '#224178', 'accent-strong': '#172e58',
    'accent-soft': 'color-mix(in srgb, #224178 11%, transparent)',
  },
  'india-day': {
    canvas: '#efe9df', 'canvas-2': '#f6f1e8',
    surface: '#fcfaf6', 'surface-solid': '#fcfaf6', 'surface-raised': '#f2ebe0',
    'glass-bg': '#fcfaf6', 'glass-bg-strong': '#fffdf9', 'glass-border': '#e4d9c9',
    border: '#e4d9c9', 'border-strong': '#c8b8a0',
    accent: '#a44713', 'accent-strong': '#7f350c',
    'accent-soft': 'color-mix(in srgb, #a44713 11%, transparent)',
  },
  diwali: {
    canvas: '#f0e6dc', 'canvas-2': '#f7efe6',
    surface: '#fdf9f4', 'surface-solid': '#fdf9f4', 'surface-raised': '#f3e7dc',
    'glass-bg': '#fdf9f4', 'glass-bg-strong': '#fffcf9', 'glass-border': '#e6d4c4',
    border: '#e6d4c4', 'border-strong': '#cab19b',
    accent: '#9a3e23', 'accent-strong': '#762d17',
    'accent-soft': 'color-mix(in srgb, #9a3e23 11%, transparent)',
  },
}

/** The night status colours: the CSS defaults in index.css, restated so Day can be undone. */
const NIGHT_STATUS = {
  good: '#7fd1a8', 'good-ink': '#0f2a1d', 'good-soft': 'rgba(127, 209, 168, .16)',
  warn: '#e6b47a', 'warn-ink': '#2a2010', 'warn-soft': 'rgba(230, 180, 122, .16)',
  danger: '#f09090', 'danger-ink': '#2a1315', 'danger-soft': 'rgba(240, 144, 144, .16)',
  'shadow-rgb': '0 0 0',
} as const
/**
 * `autoSeason`, `effects` and `keepAwake` default to on when absent, so older saved preferences pick them up.
 * With `autoSeason` on, `palette` is the regular palette used outside occasions/seasons (or when a season picks `'regular'`).
 */
export interface ThemePreference {
  style: ThemeStyle
  palette: ThemePalette
  effects?: boolean
  autoSeason?: boolean
  weatherEffects?: boolean
  intensity?: EffectIntensity
  keepAwake?: boolean
  showRail?: boolean
  appearance?: Appearance
  seasonChoices?: Partial<Record<SeasonSlot, ThemePalette | 'regular'>>
  occasions?: Partial<Record<OccasionId, boolean>>
}
export const defaultTheme: ThemePreference = { style: 'residence', palette: 'residence' }
let sunUp: boolean | null = null
let sessionTheme = { ...defaultTheme }
let storageWriteFailed = false

function parseSeasonChoices(raw: unknown): Partial<Record<SeasonSlot, ThemePalette | 'regular'>> | undefined {
  if (!raw || typeof raw !== 'object') return undefined
  const out: Partial<Record<SeasonSlot, ThemePalette | 'regular'>> = {}
  for (const slot of SEASON_SLOTS) {
    if (!Object.hasOwn(raw, slot)) continue
    const val = (raw as Record<string, unknown>)[slot]
    if (val === 'regular' || (typeof val === 'string' && Object.hasOwn(themePalettes, val))) {
      out[slot] = val as ThemePalette | 'regular'
    }
  }
  return Object.keys(out).length ? out : undefined
}

function parseOccasions(raw: unknown): Partial<Record<OccasionId, boolean>> | undefined {
  if (!raw || typeof raw !== 'object') return undefined
  const out: Partial<Record<OccasionId, boolean>> = {}
  for (const id of OCCASION_IDS) {
    if (!Object.hasOwn(raw, id)) continue
    const val = (raw as Record<string, unknown>)[id]
    if (typeof val === 'boolean') out[id] = val
  }
  return Object.keys(out).length ? out : undefined
}

export function readTheme(): ThemePreference {
  if (storageWriteFailed) return { ...sessionTheme }
  try {
    let value: unknown = JSON.parse(localStorage.getItem(THEME_STORAGE_KEY) ?? 'null')
    if (value === null) {
      // Coming from 1.x: keep effects, seasons and keep-awake, but start on the 2.0 look.
      const legacy: unknown = JSON.parse(localStorage.getItem(LEGACY_THEME_STORAGE_KEY) ?? 'null')
      if (legacy && typeof legacy === 'object') value = { ...legacy, style: defaultTheme.style, palette: defaultTheme.palette }
    }
    if (value && typeof value === 'object' && 'style' in value && 'palette' in value) {
      const seasonChoices = 'seasonChoices' in value ? parseSeasonChoices(value.seasonChoices) : undefined
      const occasions = 'occasions' in value ? parseOccasions(value.occasions) : undefined
      return {
        style: themeStyles.includes(value.style as ThemeStyle) ? value.style as ThemeStyle : defaultTheme.style,
        palette: typeof value.palette === 'string' && Object.hasOwn(themePalettes, value.palette) ? value.palette as ThemePalette : defaultTheme.palette,
        ...('effects' in value && typeof value.effects === 'boolean' ? { effects: value.effects } : {}),
        ...('autoSeason' in value && typeof value.autoSeason === 'boolean' ? { autoSeason: value.autoSeason } : {}),
        ...('weatherEffects' in value && typeof value.weatherEffects === 'boolean' ? { weatherEffects: value.weatherEffects } : {}),
        ...('intensity' in value && effectIntensities.includes(value.intensity as EffectIntensity) ? { intensity: value.intensity as EffectIntensity } : {}),
        ...('keepAwake' in value && typeof value.keepAwake === 'boolean' ? { keepAwake: value.keepAwake } : {}),
        ...('showRail' in value && typeof value.showRail === 'boolean' ? { showRail: value.showRail } : {}),
        ...('appearance' in value && appearances.includes(value.appearance as Appearance) ? { appearance: value.appearance as Appearance } : {}),
        ...(seasonChoices ? { seasonChoices } : {}),
        ...(occasions ? { occasions } : {}),
      }
    }
  } catch { return { ...sessionTheme } }
  return { ...defaultTheme }
}

/** The palette on screen: active occasion, else the season's chosen palette, else the regular palette. */
export function effectivePalette(theme: ThemePreference, now: Date = new Date()): ThemePalette {
  if (theme.autoSeason === false) return theme.palette
  const occasion = occasionForDate(now, theme.occasions)
  if (occasion) return occasion
  const slot = seasonSlotForDate(now)
  const choice = theme.seasonChoices?.[slot]
  if (choice === 'regular') return theme.palette
  if (choice && Object.hasOwn(themePalettes, choice)) return choice
  return slot
}

/**
 * Whether the Day surfaces are showing. Auto (the default) follows `sun.sun`; until Home Assistant
 * has reported it, a 7:00-19:00 local clock stands in.
 */
export function isDayAppearance(theme: ThemePreference, now: Date = new Date()): boolean {
  const appearance = theme.appearance ?? 'auto'
  if (appearance !== 'auto') return appearance === 'day'
  if (sunUp !== null) return sunUp
  const hour = now.getHours()
  return hour >= 7 && hour < 19
}

/** Called by the shell whenever `sun.sun` crosses the horizon; repaints only on a change. */
export function setSunUp(up: boolean | null) {
  if (up === sunUp) return
  sunUp = up
  paint(sessionTheme)
}

export function applyTheme(theme: ThemePreference) {
  storageWriteFailed = false
  sessionTheme = { ...theme }
  paint(theme)
  if (typeof window !== 'undefined') window.dispatchEvent(new Event('hc:theme-change'))
}

/** Re-applies the current theme, so a wall tablet left running crosses into a new season on its own. */
export function repaintTheme() {
  paint(sessionTheme)
}

/** Mixes two #rrggbb colours: `t` of `b` into `a`. */
export function mixHex(a: string, b: string, t: number): string {
  const channel = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16)
  return '#' + [0, 1, 2].map((i) => Math.round(channel(a, i) * (1 - t) + channel(b, i) * t).toString(16).padStart(2, '0')).join('')
}

/**
 * The custom properties a palette paints, by day or night. The contrast pass (2.0.2) runs over
 * every palette so seasons pick it up too. By day it takes the glare off the panes (linen, not
 * paper white), deepens the stone behind them so cards separate, and firms up borders and muted
 * text. By night it lifts panes and borders a touch off the canvas and brightens secondary text.
 */
export function themeTokens(paletteId: ThemePalette, day: boolean): Record<string, string> {
  const palette = themePalettes[paletteId]
  if (day) {
    const base: Record<string, string> = { ...DAY_TOKENS, ...(DAY_PALETTES[paletteId] ?? {}) }
    const surface = mixHex(base.surface, base.canvas, .4)
    const border = mixHex(base.border, base['border-strong'], .55)
    return {
      ...base,
      canvas: mixHex(base.canvas, base['border-strong'], .32),
      'canvas-2': mixHex(base['canvas-2'], base['border-strong'], .26),
      surface, 'surface-solid': surface, 'glass-bg': surface,
      'glass-bg-strong': mixHex(base['glass-bg-strong'], base.canvas, .3),
      'surface-raised': mixHex(base['surface-raised'], base['border-strong'], .18),
      accent: mixHex(base.accent, base.text, .12),
      'accent-soft': `color-mix(in srgb, ${base.accent} 14%, transparent)`,
      border, 'glass-border': border,
      'border-strong': mixHex(base['border-strong'], base.muted, .35),
      muted: mixHex(base.muted, base.text, .3),
      'muted-2': mixHex(base['muted-2'], base.text, .3),
      'chart-grid': `color-mix(in srgb, ${base.muted} 20%, transparent)`,
      'chart-axis': `color-mix(in srgb, ${base.muted} 42%, transparent)`,
    }
  }
  const panel = mixHex(palette.panel, palette.text, .035)
  return {
    ...NIGHT_STATUS,
    canvas: palette.canvas, 'canvas-2': palette.canvas2,
    surface: panel, 'surface-solid': panel, 'surface-raised': palette.raised,
    'glass-bg': panel, 'glass-bg-strong': palette.strong, 'glass-border': mixHex(palette.border, palette.edge, .3),
    text: palette.text, 'text-strong': palette.text,
    muted: mixHex(palette.muted, palette.text, .3), 'muted-2': mixHex(palette.muted2, palette.text, .3),
    border: mixHex(palette.border, palette.edge, .3), 'border-strong': mixHex(palette.edge, palette.text, .12),
    accent: palette.accent, 'accent-strong': palette.highlight, 'accent-ink': palette.ink,
    'accent-soft': `color-mix(in srgb, ${palette.accent} 14%, transparent)`,
    'chart-grid': `color-mix(in srgb, ${palette.muted} 14%, transparent)`,
    'chart-axis': `color-mix(in srgb, ${palette.muted} 32%, transparent)`,
  }
}

function paint(theme: ThemePreference) {
  const root = document.documentElement
  const paletteId = effectivePalette(theme)
  root.dataset.themeStyle = theme.style
  root.dataset.themePalette = paletteId
  root.dataset.themeEffects = theme.effects === false ? 'off' : 'on'
  root.dataset.themeIntensity = theme.intensity ?? 'medium'
  root.dataset.themeWeather = theme.weatherEffects === false ? 'off' : 'on'
  root.dataset.themeKeepAwake = theme.keepAwake === false ? 'off' : 'on'
  root.dataset.navRail = theme.showRail === true ? 'on' : 'off'
  const day = isDayAppearance(theme)
  root.dataset.appearance = day ? 'day' : 'night'
  root.style.colorScheme = day ? 'light' : 'dark'
  const tokens = themeTokens(paletteId, day)
  for (const [name, value] of Object.entries(tokens)) root.style.setProperty(`--${name}`, value)
}

export function saveTheme(theme: ThemePreference): boolean {
  applyTheme(theme)
  try {
    localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify(theme))
    return true
  } catch {
    storageWriteFailed = true
    return false
  }
}

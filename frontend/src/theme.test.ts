import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  applyTheme, defaultTheme, effectivePalette, isDayAppearance,
  mixHex, readTheme, repaintTheme, saveTheme, setSunUp, THEME_STORAGE_KEY, themePalettes, themeStyles,
  themeTokens, type ThemePalette,
} from './theme'

afterEach(() => { vi.useRealTimers() })

beforeEach(() => {
  vi.restoreAllMocks()
  // Mid-June, outside every occasion, during Summer.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 5, 15, 12))
  localStorage.clear()
  setSunUp(null)
  applyTheme(defaultTheme)
})

function luminance(hex: string) {
  const channels = [1, 3, 5].map((offset) => {
    const channel = parseInt(hex.slice(offset, offset + 2), 16) / 255
    return channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4
  })
  return channels[0] * .2126 + channels[1] * .7152 + channels[2] * .0722
}

function contrastRatio(a: string, b: string) {
  const la = luminance(a)
  const lb = luminance(b)
  return (Math.max(la, lb) + .05) / (Math.min(la, lb) + .05)
}

describe('theme preferences', () => {
  it('keeps text and semantic status colors readable on raised panels by night and day', () => {
    for (const id of Object.keys(themePalettes) as ThemePalette[]) {
      const night = themeTokens(id, false)
      for (const color of [night.text, night.muted, night['muted-2'], night.accent, night.good, night.warn, night.danger]) {
        expect(contrastRatio(color, night['surface-raised']), `${id} night: ${color}`).toBeGreaterThanOrEqual(4.5)
      }
      expect(contrastRatio(night.accent, night['accent-ink']), `${id} ink`).toBeGreaterThanOrEqual(4.5)

      const day = themeTokens(id, true)
      for (const color of [day.text, day['text-strong'], day.muted, day['muted-2'], day.accent, day.good, day.warn, day.danger]) {
        expect(contrastRatio(color, day['surface-raised']), `${id} day: ${color}`).toBeGreaterThanOrEqual(4.5)
      }
      expect(contrastRatio(day.accent, day['accent-ink']), `${id} day ink`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('separates panes from the canvas, and keeps day panes off paper white', () => {
    for (const id of Object.keys(themePalettes) as ThemePalette[]) {
      const day = themeTokens(id, true)
      expect(contrastRatio(day.surface, day.canvas), `${id} day pane vs canvas`).toBeGreaterThanOrEqual(1.18)
      expect(luminance(day.surface), `${id} day pane glare`).toBeLessThan(.93)
      expect(contrastRatio(day.border, day.surface), `${id} day border`).toBeGreaterThanOrEqual(1.3)
      const night = themeTokens(id, false)
      expect(contrastRatio(night.border, night.surface), `${id} night border`).toBeGreaterThanOrEqual(1.3)
    }
  })

  it('mixes hex colours', () => {
    expect(mixHex('#000000', '#ffffff', .5)).toBe('#808080')
    expect(mixHex('#123456', '#abcdef', 0)).toBe('#123456')
  })

  it('defaults to the 2.0 Residence theme', () => {
    expect(readTheme()).toEqual(defaultTheme)
  })

  it('persists seasonal effects and defaults old preferences to enabled', () => {
    saveTheme({ style: 'hybrid', palette: 'holidays', effects: false })
    expect(readTheme().effects).toBe(false)
    expect(document.documentElement.dataset.themeEffects).toBe('off')
    saveTheme({ style: 'retro', palette: 'halloween' })
    expect(document.documentElement.dataset.themeEffects).toBe('on')
  })

  it('keeps the screen on by default, and remembers when the household turns that off', () => {
    expect(readTheme().keepAwake).toBeUndefined()
    saveTheme({ ...defaultTheme })
    expect(document.documentElement.dataset.themeKeepAwake).toBe('on')
    saveTheme({ ...defaultTheme, keepAwake: false })
    expect(readTheme().keepAwake).toBe(false)
    expect(document.documentElement.dataset.themeKeepAwake).toBe('off')
  })

  it('persists and applies every style and palette combination', () => {
    for (const style of themeStyles) {
      for (const palette of Object.keys(themePalettes) as Array<keyof typeof themePalettes>) {
        const theme = { style, palette, appearance: 'night' as const, autoSeason: false }
        expect(saveTheme(theme)).toBe(true)
        expect(readTheme()).toEqual(theme)
        expect(document.documentElement.dataset.themeStyle).toBe(style)
        expect(document.documentElement.style.getPropertyValue('--accent')).toBe(themePalettes[palette].accent)
        expect(document.documentElement.style.getPropertyValue('--surface-solid')).toBe(themeTokens(palette, false)['surface-solid'])
      }
    }
  })

  it('rejects malformed and unknown saved values', () => {
    for (const value of ['invalid', 'null', '42', '{"style":"unknown","palette":"__proto__"}']) {
      localStorage.setItem(THEME_STORAGE_KEY, value)
      expect(readTheme()).toEqual(defaultTheme)
    }
  })

  it('keeps the theme usable when storage is blocked', () => {
    localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify(defaultTheme))
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
    expect(saveTheme({ style: 'modern', palette: 'arctic', autoSeason: false })).toBe(false)
    expect(readTheme()).toEqual({ style: 'modern', palette: 'arctic', autoSeason: false })
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
    expect(readTheme()).toEqual({ style: 'modern', palette: 'arctic', autoSeason: false })
    expect(document.documentElement.dataset.themePalette).toBe('arctic')
  })

  it('follows the seasons by default, supports per-season choices, and lets the household turn seasons off', () => {
    vi.setSystemTime(new Date(2026, 10, 15, 12))
    expect(effectivePalette({ style: 'hybrid', palette: 'arctic' })).toBe('fall')
    saveTheme({ style: 'hybrid', palette: 'arctic', appearance: 'night' })
    expect(document.documentElement.dataset.themePalette).toBe('fall')
    expect(document.documentElement.style.getPropertyValue('--accent')).toBe(themePalettes.fall.accent)

    // Per-season choice: use regular palette for summer, or pick a specific palette.
    vi.setSystemTime(new Date(2026, 5, 15, 12))
    expect(effectivePalette({ style: 'residence', palette: 'residence', seasonChoices: { summer: 'regular' } })).toBe('residence')
    expect(effectivePalette({ style: 'residence', palette: 'residence', seasonChoices: { summer: 'arctic' } })).toBe('arctic')

    // Disabling an occasion falls back to the active season.
    vi.setSystemTime(new Date(2026, 6, 4, 12))
    expect(effectivePalette({ style: 'residence', palette: 'residence' })).toBe('july4')
    expect(effectivePalette({ style: 'residence', palette: 'residence', occasions: { july4: false } })).toBe('summer')

    saveTheme({ style: 'hybrid', palette: 'arctic', autoSeason: false })
    expect(document.documentElement.dataset.themePalette).toBe('arctic')
    expect(readTheme().autoSeason).toBe(false)
  })

  it('crosses into the next season on repaint without a reload', () => {
    vi.setSystemTime(new Date(2026, 10, 30, 23, 59))
    applyTheme({ style: 'hybrid', palette: 'phosphor' })
    expect(document.documentElement.dataset.themePalette).toBe('fall')
    vi.setSystemTime(new Date(2026, 11, 1, 0, 1))
    repaintTheme()
    expect(document.documentElement.dataset.themePalette).toBe('holidays')
  })

  it('persists effect intensity and ignores unknown values', () => {
    saveTheme({ style: 'hybrid', palette: 'holidays', intensity: 'blizzard' })
    expect(readTheme().intensity).toBe('blizzard')
    expect(document.documentElement.dataset.themeIntensity).toBe('blizzard')
    localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify({ style: 'hybrid', palette: 'holidays', intensity: 'hurricane' }))
    expect(readTheme().intensity).toBeUndefined()
  })

  it('starts 1.x households on the new look but keeps their other choices', () => {
    localStorage.setItem('home-panel.theme.v1', JSON.stringify({ style: 'retro', palette: 'ember', keepAwake: false }))
    expect(readTheme()).toEqual({ ...defaultTheme, keepAwake: false })
  })

  it('switches to the Day surfaces with the sun and paints daytime seasonal accents', () => {
    saveTheme({ ...defaultTheme, autoSeason: false })
    setSunUp(true)
    expect(document.documentElement.dataset.appearance).toBe('day')
    expect(document.documentElement.style.getPropertyValue('--canvas')).toBe(themeTokens('residence', true).canvas)

    saveTheme({ ...defaultTheme, palette: 'holidays', autoSeason: false })
    expect(document.documentElement.style.getPropertyValue('--accent')).toBe(themeTokens('holidays', true).accent)

    setSunUp(false)
    expect(document.documentElement.dataset.appearance).toBe('night')
    expect(document.documentElement.style.getPropertyValue('--canvas')).toBe(themePalettes.holidays.canvas)
    expect(isDayAppearance({ ...defaultTheme, appearance: 'day' })).toBe(true)
    expect(isDayAppearance({ ...defaultTheme, appearance: 'night' })).toBe(false)
  })

  it('hides the navigation rail by default and persists opting in', () => {
    expect(document.documentElement.dataset.navRail).toBe('off')
    saveTheme({ ...defaultTheme, showRail: true })
    expect(readTheme().showRail).toBe(true)
    expect(document.documentElement.dataset.navRail).toBe('on')
  })
})

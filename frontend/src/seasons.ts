import type { HAEntity } from './types'

export const SEASON_SLOTS = ['winter', 'spring', 'summer', 'fall'] as const
export type SeasonSlot = typeof SEASON_SLOTS[number]

export const OCCASION_IDS = ['ugadi', 'july4', 'india-day', 'halloween', 'diwali', 'holidays'] as const
export type OccasionId = typeof OCCASION_IDS[number]

export type SeasonalPalette = SeasonSlot | OccasionId

export const SEASON_META: Record<SeasonSlot, { label: string; window: string }> = {
  winter: { label: 'Winter', window: 'Jan – Feb' },
  spring: { label: 'Spring', window: 'Mar – May' },
  summer: { label: 'Summer', window: 'Jun – Aug' },
  fall: { label: 'Fall', window: 'Sep – Nov' },
}

export const OCCASION_META: Record<OccasionId, { label: string; window: string }> = {
  ugadi: { label: 'Ugadi', window: 'Spring lunar' },
  july4: { label: 'July 4th', window: 'Jul 1 – 5' },
  'india-day': { label: 'India Independence', window: 'Aug 12 – 16' },
  halloween: { label: 'Halloween', window: 'Oct 15 – 31' },
  diwali: { label: 'Diwali', window: 'Autumn lunar' },
  holidays: { label: 'Holidays', window: 'Dec 1 – Jan 6' },
}

const UGADI_DATES: Record<number, readonly [number, number]> = {
  2025: [3, 30], 2026: [3, 19], 2027: [4, 7], 2028: [3, 27], 2029: [3, 16], 2030: [4, 3],
  2031: [3, 23], 2032: [4, 11], 2033: [3, 31], 2034: [3, 20], 2035: [4, 9],
}

const DIWALI_DATES: Record<number, readonly [number, number]> = {
  2025: [10, 20], 2026: [11, 8], 2027: [10, 29], 2028: [10, 17], 2029: [11, 5], 2030: [10, 26],
  2031: [11, 14], 2032: [11, 2], 2033: [10, 22], 2034: [11, 10], 2035: [10, 30],
}

function daysBetweenLocal(from: Date, monthOneBased: number, day: number): number {
  const start = Date.UTC(from.getFullYear(), from.getMonth(), from.getDate())
  const target = Date.UTC(from.getFullYear(), monthOneBased - 1, day)
  return Math.round((target - start) / 86_400_000)
}

function lunarWindowDays(date: Date, table: Record<number, readonly [number, number]>, before: number, after: number): number | null {
  const entry = table[date.getFullYear()]
  if (!entry) return null
  const delta = daysBetweenLocal(date, entry[0], entry[1])
  return delta >= -after && delta <= before ? delta : null
}

/** Meteorological seasons: Winter (Dec–Feb), Spring (Mar–May), Summer (Jun–Aug), Fall (Sep–Nov). */
export function seasonSlotForDate(date: Date): SeasonSlot {
  const month = date.getMonth()
  if (month >= 2 && month <= 4) return 'spring'
  if (month >= 5 && month <= 7) return 'summer'
  if (month >= 8 && month <= 10) return 'fall'
  return 'winter'
}

/** Active cultural or holiday occasion for a date, respecting per-occasion toggles. */
export function occasionForDate(date: Date, enabled?: Partial<Record<OccasionId, boolean>>): OccasionId | null {
  const isOn = (id: OccasionId) => enabled?.[id] !== false
  const month = date.getMonth()
  const day = date.getDate()

  if (isOn('holidays') && (month === 11 || (month === 0 && day <= 6))) return 'holidays'
  if (isOn('ugadi') && lunarWindowDays(date, UGADI_DATES, 2, 1) !== null) return 'ugadi'
  if (isOn('july4') && month === 6 && day >= 1 && day <= 5) return 'july4'
  if (isOn('india-day') && month === 7 && day >= 12 && day <= 16) return 'india-day'
  // Diwali takes precedence over Halloween during its 5-day window if they overlap in late October.
  if (isOn('diwali') && lunarWindowDays(date, DIWALI_DATES, 3, 1) !== null) return 'diwali'
  if (isOn('halloween') && month === 9 && day >= 15 && day <= 31) return 'halloween'
  return null
}

/** Active seasonal or holiday palette for a date (occasions take precedence over base seasons). */
export function seasonForDate(date: Date): SeasonalPalette | null {
  return occasionForDate(date) ?? seasonSlotForDate(date)
}

/** Shown from December 1; a countdown in November felt too early. */
export function christmasCountdown(date: Date): string | null {
  if (date.getMonth() !== 11 || date.getDate() > 25) return null
  const day = date.getDate()
  if (day === 25) return 'Merry Christmas'
  if (day === 24) return 'Christmas Eve · 1 sleep to go'
  return `${25 - day} sleeps to Christmas`
}

/** Countdown or greeting for whichever occasion is currently active. */
export function occasionCountdown(date: Date, enabled?: Partial<Record<OccasionId, boolean>>): string | null {
  const occasion = occasionForDate(date, enabled)
  if (!occasion) return null
  if (occasion === 'holidays') return christmasCountdown(date)
  if (occasion === 'ugadi') {
    const delta = lunarWindowDays(date, UGADI_DATES, 2, 1)
    if (delta === null) return null
    return delta <= 0 ? 'Happy Ugadi' : `Ugadi in ${delta} ${delta === 1 ? 'day' : 'days'}`
  }
  if (occasion === 'july4') {
    const day = date.getDate()
    if (day >= 4) return 'Happy 4th of July'
    const delta = 4 - day
    return `July 4th in ${delta} ${delta === 1 ? 'day' : 'days'}`
  }
  if (occasion === 'india-day') {
    const day = date.getDate()
    if (day >= 15) return 'Happy Independence Day'
    const delta = 15 - day
    return `Aug 15 in ${delta} ${delta === 1 ? 'day' : 'days'}`
  }
  if (occasion === 'diwali') {
    const delta = lunarWindowDays(date, DIWALI_DATES, 3, 1)
    if (delta === null) return null
    return delta <= 0 ? 'Happy Diwali' : `Diwali in ${delta} ${delta === 1 ? 'day' : 'days'}`
  }
  if (occasion === 'halloween') {
    const day = date.getDate()
    if (day === 31) return 'Happy Halloween'
    const delta = 31 - day
    return `Halloween in ${delta} ${delta === 1 ? 'day' : 'days'}`
  }
  return null
}

export interface SeasonalWeather {
  tempC: number | null
  windKmh: number
  /** Where the wind blows *towards* on screen: -1 is leftwards, 1 rightwards. */
  windX: number
  snowing: boolean
  raining: boolean
  /** Home Assistant's condition word: 'rainy', 'fog', 'clear-night', 'lightning-rainy'… */
  condition: string | null
}

const CALM: SeasonalWeather = { tempC: null, windKmh: 0, windX: 0, snowing: false, raining: false, condition: null }

function toKmh(speed: number, unit: unknown): number {
  if (unit === 'mph') return speed * 1.609
  if (unit === 'm/s') return speed * 3.6
  if (unit === 'kn') return speed * 1.852
  return speed
}

/** Reads the forecast entity the Weather page already uses. Anything missing reads as calm. */
export function seasonalWeather(entities: Map<string, HAEntity>): SeasonalWeather {
  const weather = entities.get('weather.forecast_home') ?? Array.from(entities.values()).find((entity) => entity.entity_id.startsWith('weather.'))
  if (!weather) return CALM
  const { temperature, temperature_unit: tempUnit, wind_speed: windSpeed, wind_speed_unit: windUnit, wind_bearing: bearing } = weather.attributes
  const rawTemp = typeof temperature === 'number' ? temperature : null
  const tempC = rawTemp === null ? null : tempUnit === '°F' ? (rawTemp - 32) * 5 / 9 : rawTemp
  const windKmh = typeof windSpeed === 'number' ? toKmh(windSpeed, windUnit) : 0
  // Meteorological bearing is where the wind comes *from*; a westerly (270°) blows to the right.
  const windX = typeof bearing === 'number' ? -Math.sin((bearing * Math.PI) / 180) : 0
  const condition = weather.state
  return {
    tempC,
    windKmh,
    windX,
    snowing: condition === 'snowy' || condition === 'snowy-rainy',
    raining: condition === 'rainy' || condition === 'pouring' || condition === 'lightning-rainy',
    condition: condition || null,
  }
}

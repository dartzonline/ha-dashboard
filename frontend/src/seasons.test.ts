import { describe, expect, it } from 'vitest'
import { christmasCountdown, occasionCountdown, occasionForDate, seasonalWeather, seasonForDate, seasonSlotForDate } from './seasons'
import type { HAEntity } from './types'

const day = (month: number, date: number, year = 2026) => new Date(year, month - 1, date, 12)

function weather(state: string, attributes: Record<string, unknown>): Map<string, HAEntity> {
  const entity = { entity_id: 'weather.forecast_home', state, attributes, last_changed: '', last_updated: '' }
  return new Map([[entity.entity_id, entity]])
}

describe('seasonForDate', () => {
  it('covers all four seasons and cultural occasions across the year', () => {
    expect(seasonSlotForDate(day(1, 15))).toBe('winter')
    expect(seasonSlotForDate(day(4, 15))).toBe('spring')
    expect(seasonSlotForDate(day(7, 15))).toBe('summer')
    expect(seasonSlotForDate(day(9, 30))).toBe('fall')

    expect(seasonForDate(day(1, 15))).toBe('winter')
    expect(seasonForDate(day(3, 19))).toBe('ugadi')
    expect(seasonForDate(day(4, 15))).toBe('spring')
    expect(seasonForDate(day(6, 15))).toBe('summer')
    expect(seasonForDate(day(7, 3))).toBe('july4')
    expect(seasonForDate(day(8, 15))).toBe('india-day')
    expect(seasonForDate(day(9, 30))).toBe('fall')
    expect(seasonForDate(day(10, 14))).toBe('fall')
    expect(seasonForDate(day(10, 15))).toBe('halloween')
    expect(seasonForDate(day(10, 31))).toBe('halloween')
    expect(seasonForDate(day(11, 1))).toBe('fall')
    expect(seasonForDate(day(11, 8))).toBe('diwali')
    expect(seasonForDate(day(12, 1))).toBe('holidays')
    expect(seasonForDate(new Date(2027, 0, 6, 23))).toBe('holidays')
    expect(seasonForDate(new Date(2027, 0, 7))).toBe('winter')
  })

  it('respects disabled occasions and falls back cleanly', () => {
    expect(occasionForDate(day(7, 4), { july4: false })).toBeNull()
    expect(occasionForDate(day(8, 15), { 'india-day': false })).toBeNull()
    expect(occasionForDate(day(3, 19), { ugadi: false })).toBeNull()
  })
})

describe('christmasCountdown and occasionCountdown', () => {
  it('stays quiet in November and counts down from December 1', () => {
    expect(christmasCountdown(day(11, 30))).toBeNull()
    expect(christmasCountdown(day(12, 1))).toBe('24 sleeps to Christmas')
    expect(christmasCountdown(day(12, 13))).toBe('12 sleeps to Christmas')
    expect(christmasCountdown(day(12, 24))).toBe('Christmas Eve · 1 sleep to go')
    expect(christmasCountdown(day(12, 25))).toBe('Merry Christmas')
    expect(christmasCountdown(day(12, 26))).toBeNull()
  })

  it('provides festive greetings and countdowns for active occasions', () => {
    expect(occasionCountdown(day(3, 17))).toBe('Ugadi in 2 days')
    expect(occasionCountdown(day(3, 19))).toBe('Happy Ugadi')
    expect(occasionCountdown(day(7, 2))).toBe('July 4th in 2 days')
    expect(occasionCountdown(day(7, 4))).toBe('Happy 4th of July')
    expect(occasionCountdown(day(8, 13))).toBe('Aug 15 in 2 days')
    expect(occasionCountdown(day(8, 15))).toBe('Happy Independence Day')
    expect(occasionCountdown(day(11, 6))).toBe('Diwali in 2 days')
    expect(occasionCountdown(day(11, 8))).toBe('Happy Diwali')
    expect(occasionCountdown(day(11, 8), { diwali: false })).toBeNull()
  })
})

describe('seasonalWeather', () => {
  it('reads Fahrenheit, mph and a westerly wind as rightward', () => {
    const reading = seasonalWeather(weather('snowy', { temperature: 23, temperature_unit: '°F', wind_speed: 10, wind_speed_unit: 'mph', wind_bearing: 270 }))
    expect(reading.tempC).toBeCloseTo(-5)
    expect(reading.windKmh).toBeCloseTo(16.09, 1)
    expect(reading.windX).toBeCloseTo(1)
    expect(reading.snowing).toBe(true)
  })

  it('treats a missing weather entity as calm', () => {
    expect(seasonalWeather(new Map())).toEqual({ tempC: null, windKmh: 0, windX: 0, snowing: false, raining: false, condition: null })
  })
})

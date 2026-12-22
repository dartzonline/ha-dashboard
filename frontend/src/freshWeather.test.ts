import { describe, expect, it } from 'vitest'
import { withFreshWeather } from './freshWeather'
import type { HAEntity } from './types'

const NOW = Date.parse('2026-12-21T12:00:00Z')
const entity = (entity_id: string, state: string, last_updated: string, attributes = {}): HAEntity => ({ entity_id, state, attributes, last_changed: last_updated, last_updated }) as HAEntity
const weather = entity('weather.forecast_home', 'cloudy', '2026-12-21T11:30:00Z', { temperature: 65, temperature_unit: '°F' })
const map = (...items: HAEntity[]) => new Map(items.map((item) => [item.entity_id, item]))

describe('withFreshWeather', () => {
  it('replaces an outdoor sensor that froze days ago', () => {
    const entities = map(weather, entity('sensor.open_weather_temperature', '37', '2026-12-15T05:22:00Z', { unit_of_measurement: '°F' }))
    expect(withFreshWeather(entities, NOW).get('sensor.open_weather_temperature')?.state).toBe('65')
    expect(entities.get('sensor.open_weather_temperature')?.state).toBe('37')
  })

  it('leaves a sensor that is still reporting, and a house without a forecast, alone', () => {
    const live = map(weather, entity('sensor.open_weather_temperature', '63', '2026-12-21T11:50:00Z'))
    expect(withFreshWeather(live, NOW)).toBe(live)
    const noForecast = map(entity('sensor.open_weather_temperature', '37', '2026-12-15T05:22:00Z'))
    expect(withFreshWeather(noForecast, NOW)).toBe(noForecast)
  })
})

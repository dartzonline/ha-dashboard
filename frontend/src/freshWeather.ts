import type { HAEntity } from './types'

/** An outdoor reading that has not changed for this long has stopped reporting: real air moves. */
const STALE_MS = 3 * 3_600_000

/** The outdoor sensors the panel reads, and where the forecast entity keeps the same thing. */
const STAND_INS: Record<string, string> = {
  'sensor.open_weather_temperature': 'temperature',
  'sensor.open_weather_humidity': 'humidity',
  'sensor.open_weather_windspeed': 'wind_speed',
}

/**
 * Swaps outdoor sensors that have frozen for the weather entity's own reading. When the hub that
 * feeds them dies, Home Assistant keeps the last value for ever, and the panel went on showing 37°
 * for a week of 65° days. Done once, on the entity map, so every page agrees.
 */
export function withFreshWeather(entities: Map<string, HAEntity>, now: number): Map<string, HAEntity> {
  const weather = entities.get('weather.forecast_home') ?? Array.from(entities.values()).find((entity) => entity.entity_id.startsWith('weather.'))
  if (!weather) return entities
  let result = entities
  for (const [entityId, attribute] of Object.entries(STAND_INS)) {
    const sensor = entities.get(entityId)
    const value = weather.attributes[attribute]
    const updated = Date.parse(sensor?.last_updated ?? '')
    if (!sensor || typeof value !== 'number' || !(now - updated > STALE_MS)) continue
    if (result === entities) result = new Map(entities)
    const unit = weather.attributes[`${attribute}_unit`] ?? sensor.attributes.unit_of_measurement
    result.set(entityId, { ...sensor, state: String(value), last_updated: weather.last_updated, attributes: { ...sensor.attributes, unit_of_measurement: unit } })
  }
  return result
}

import { friendlyName } from './entityNames'
import type { HAEntity, LightAutoOffSettings } from './types'

/**
 * Lights the backend's house-watch flags as left on (2h, or halfway to the switch-off
 * when that is sooner), mirrored here so the UtilityRail can surface the same finding
 * without an extra round trip. Kept in sync with `house_watch.py`'s LIGHT_WARN_AFTER_S,
 * EXEMPT_LIGHT_TERMS and the household's auto-off settings.
 */
const WARN_AFTER_MS = 2 * 60 * 60 * 1000
const EXEMPT_LIGHT_TERMS = ['landscape', 'christmas', 'xmas']

/** The Hatch's night light and clock are meant to stay on (and the clock blinks on a schedule). */
export function isHatchLight(entityId: string): boolean {
  return /^light\.\w*hatch\w*_(night_light|clock_display)$/.test(entityId)
}

/** A gadget's own screen or status lamp (Echo Show, Hatch): a light to Home Assistant, not to the room. */
export function isGadgetPart(entityId: string): boolean {
  return /^light\.\w+_(screen|indicator)$/.test(entityId)
}

function isExemptLight(entity: HAEntity): boolean {
  const searchable = `${entity.entity_id} ${friendlyName(entity)}`.toLowerCase()
  return isHatchLight(entity.entity_id) || isGadgetPart(entity.entity_id) || EXEMPT_LIGHT_TERMS.some((term) => searchable.includes(term))
}

function isGroup(entity: HAEntity): boolean {
  return Array.isArray(entity.attributes.entity_id) || Boolean(entity.attributes.is_hue_group)
}

export interface LongRunningLight {
  entity: HAEntity
  onMs: number
}

export function lightWarnAfterMs(autoOffMinutes: number): number {
  return Math.min(WARN_AFTER_MS, (autoOffMinutes * 60_000) / 2)
}

export function longRunningLights(entities: HAEntity[], nowMs: number, settings: LightAutoOffSettings): LongRunningLight[] {
  const warnAfterMs = lightWarnAfterMs(settings.minutes)
  return entities
    .filter((entity) => entity.entity_id.startsWith('light.') && entity.state === 'on')
    .filter((entity) => !settings.excludedIds.includes(entity.entity_id) && !isExemptLight(entity) && !isGroup(entity))
    .map((entity) => ({ entity, onMs: nowMs - new Date(entity.last_changed).getTime() }))
    .filter(({ onMs }) => Number.isFinite(onMs) && onMs >= warnAfterMs)
    .sort((left, right) => right.onMs - left.onMs)
}

/** '2h 05m', or '45m' under an hour. */
export function formatOnDuration(ms: number): string {
  const totalMinutes = Math.floor(ms / 60000)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  return hours ? `${hours}h ${String(minutes).padStart(2, '0')}m` : `${minutes}m`
}

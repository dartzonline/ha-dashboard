import { useEffect, useState } from 'react'
import type { HAEntity } from './types'

/** Shown from midnight until 6 am. */
export const NIGHT_START_HOUR = 0
export const NIGHT_END_HOUR = 6
/** Minutes without a touch before the clock takes over. */
export const IDLE_MS = 2 * 60_000
/** A tap wakes the full dashboard for this long. */
export const WAKE_MS = 15 * 60_000

export function isNightClockHour(now: Date) {
  const hour = now.getHours()
  return hour >= NIGHT_START_HOUR && hour < NIGHT_END_HOUR
}

/**
 * True once nobody has touched the panel for `idleMs`; any touch, key or scroll resets it. Touches
 * on the night clock itself do not count: if they did, the clock would vanish on pointerdown and
 * the tap's click would land on whatever is underneath (a light switch at 3 am). The clock's own
 * tap handler calls `reset` instead, after the click has been used up by the clock.
 */
export function useIdle(idleMs: number): [boolean, () => void] {
  const [idle, setIdle] = useState(false)
  const [epoch, setEpoch] = useState(0)
  useEffect(() => {
    let timer = window.setTimeout(() => setIdle(true), idleMs)
    const reset = (event: Event) => {
      if (event.target instanceof Element && event.target.closest('.night-clock')) return
      setIdle(false)
      window.clearTimeout(timer)
      timer = window.setTimeout(() => setIdle(true), idleMs)
    }
    const events = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const
    events.forEach((name) => window.addEventListener(name, reset, { passive: true, capture: true }))
    return () => {
      window.clearTimeout(timer)
      events.forEach((name) => window.removeEventListener(name, reset, { capture: true }))
    }
  }, [idleMs, epoch])
  const reset = () => {
    setIdle(false)
    setEpoch((value) => value + 1)
  }
  return [idle, reset]
}

/** Which doors, windows and locks are open, for the night clock (same rule as Security). */
export function nightOpenings(entities: Map<string, HAEntity>, ids: string[]): string[] {
  return ids
    .map((id) => entities.get(id))
    .filter((entity): entity is HAEntity => Boolean(entity) && ['unlocked', 'open', 'on', 'opening'].includes(entity!.state))
    .map((entity) => String(entity.attributes.friendly_name ?? entity.entity_id))
}

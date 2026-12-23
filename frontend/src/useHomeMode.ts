import { useCallback, useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'

export type HomeModeId = 'home' | 'away' | 'night' | 'guest' | 'vacation'

export interface HomeModeSettings {
  auto: boolean
  nightStart: string
  nightEnd: string
  phones: string[]
  awayAfterMinutes: number
  actions: Record<HomeModeId, Record<string, boolean>>
  vacationLights: string[]
  petCare: { enabled: boolean; sensor: string; low: number; high: number }
}

export interface PetStatus {
  enabled: boolean
  watching: boolean
  temperature: number | null
  unit: string
  status: 'ok' | 'cold' | 'hot' | 'unknown'
}

export interface HomeModeState {
  mode: HomeModeId
  since: number
  manual: boolean
  pet: PetStatus | null
  settings: HomeModeSettings
}

/** Sections a guest does not see: the car, trips, photos and the house's inner workings. */
export const GUEST_HIDDEN_SECTIONS = new Set(['volvo', 'flights', 'photos', 'network', 'adguard', 'habits', 'comfort', 'review', 'health', 'maintenance', 'energy', 'scenes', 'rules'])

const POLL_MS = 30_000
const MODE_IDS = new Set(['home', 'away', 'night', 'guest', 'vacation'])

/** An older add-on, or anything else answering, must not crash the top bar. */
function isModeState(value: unknown): value is HomeModeState {
  const data = value as Partial<HomeModeState> | null
  return Boolean(data && typeof data === 'object' && MODE_IDS.has(String(data.mode)) && data.settings && typeof data.settings === 'object')
}

/** The add-on's current home mode, shared by every tablet, polled twice a minute. */
export function useHomeMode() {
  const [state, setState] = useState<HomeModeState | null>(null)

  const load = useCallback(async () => {
    try {
      const response = await fetch(apiUrl('modes'), { signal: timeoutSignal(15_000) })
      if (!response.ok) return
      const data = await response.json()
      if (isModeState(data)) setState(data)
    } catch {
      // Kept as it was; the next poll tries again.
    }
  }, [])

  useEffect(() => {
    const first = window.setTimeout(() => void load(), 0)
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [load])

  async function setMode(mode: HomeModeId) {
    const response = await fetch(apiUrl('modes'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode }) })
    if (!response.ok) throw await responseError(response, 'Could not change the mode')
    const data = await response.json()
    if (isModeState(data)) setState(data)
  }

  async function saveSettings(settings: HomeModeSettings) {
    const response = await fetch(apiUrl('config'), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ homeModes: settings }) })
    if (!response.ok) throw await responseError(response, 'Could not save the mode settings')
    await load()
  }

  return { state, setMode, saveSettings }
}

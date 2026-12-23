import { useCallback, useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'

/** A device whose shown state is old because it stopped reporting (see backend/app/silence.py). */
export interface SilentDevice {
  entityId: string
  name: string
  kind: 'lock' | 'garage' | 'door' | 'leak' | 'smoke' | 'motion'
  shown: string | null
  reason: 'contradiction' | 'hub' | 'unavailable'
  detail: string
  lastHeard: string | null
}

export interface CheckRow { id: string; status: 'ok' | 'todo' | 'unsure'; label: string; detail: string }
export interface Evening { show: boolean; rows: CheckRow[]; canFix: boolean }
export interface Leaving { show: boolean; usual: string | null; rows: CheckRow[] }

export interface PrepRow extends CheckRow { byHand: boolean }
/** What to do before the weather in the forecast (see backend/app/storm.py). */
export interface StormPrep { show: boolean; weather: { id: string; kind: string; title: string; severity: string }[]; rows: PrepRow[] }
export interface LaundryMachine { id: string; kind: 'washer' | 'dryer'; name: string; status: 'running' | 'waiting' | 'idle'; detail: string; minutesLeft: number | null; late: boolean }

const POLL_MS = 60_000
const NONE: ReadonlyMap<string, SilentDevice> = new Map()

export async function readHouse<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(apiUrl(path), { signal: signal ?? timeoutSignal(30_000) })
  if (!response.ok) throw await responseError(response, 'Could not read the house')
  return response.json() as Promise<T>
}

export async function sendHouse<T>(path: string, method: 'POST' | 'DELETE', body?: unknown): Promise<T> {
  const response = await fetch(apiUrl(path), {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: timeoutSignal(30_000),
  })
  if (!response.ok) throw await responseError(response, 'That did not work')
  return response.json() as Promise<T>
}

/** Silent devices, laundry, storm prep, and the bedtime and leaving cards when it is time for them. Read once a minute. */
export function useHouseChecks(guest: boolean) {
  const [silent, setSilent] = useState<ReadonlyMap<string, SilentDevice>>(NONE)
  const [evening, setEvening] = useState<Evening | null>(null)
  const [leaving, setLeaving] = useState<Leaving | null>(null)

  const [storm, setStorm] = useState<StormPrep | null>(null)
  const [laundry, setLaundry] = useState<LaundryMachine[]>([])

  const load = useCallback(async () => {
    const [devices, night, morning, weather, machines] = await Promise.allSettled([
      readHouse<{ items: SilentDevice[] }>('silent'),
      guest ? Promise.resolve(null) : readHouse<Evening>('bedtime'),
      guest ? Promise.resolve(null) : readHouse<Leaving>('leaving'),
      guest ? Promise.resolve(null) : readHouse<StormPrep>('storm'),
      guest ? Promise.resolve(null) : readHouse<{ machines: LaundryMachine[] }>('laundry'),
    ])
    // A failed read keeps the last answer: a warning must not vanish because one request did.
    if (devices.status === 'fulfilled') setSilent(new Map((devices.value.items ?? []).map((item) => [item.entityId, item])))
    if (night.status === 'fulfilled') setEvening(night.value)
    if (morning.status === 'fulfilled') setLeaving(morning.value)
    if (weather.status === 'fulfilled') setStorm(weather.value)
    if (machines.status === 'fulfilled') setLaundry(machines.value?.machines ?? [])
  }, [guest])

  useEffect(() => {
    const first = window.setTimeout(() => void load(), 0)
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [load])

  return { silent, evening, leaving, storm, laundry, reload: load, setEvening, setStorm, setLaundry }
}

/** "since Dec 14", or how long ago when it is recent. */
export function lastHeardWords(iso: string | null, now = Date.now()) {
  if (!iso) return 'not heard from'
  const hours = (now - Date.parse(iso)) / 3_600_000
  if (!Number.isFinite(hours)) return 'not heard from'
  if (hours < 1) return 'last heard within the hour'
  if (hours < 24) return `last heard ${Math.round(hours)} h ago`
  return `last heard ${new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric' })}`
}

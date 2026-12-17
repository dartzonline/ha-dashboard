import { useCallback, useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'
import type { HolidayReport } from './holidayLights'

const REFRESH_MS = 60_000

async function send(path: string, method: string, body?: unknown): Promise<HolidayReport> {
  const response = await fetch(apiUrl(path), {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: timeoutSignal(20_000),
  })
  if (!response.ok) throw await responseError(response, 'Holiday lights request failed')
  return response.json() as Promise<HolidayReport>
}

/** The Holiday lights group: its report (refreshed each minute) and the actions on it. */
export function useHolidayLights() {
  const [report, setReport] = useState<HolidayReport | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const reload = useCallback(async () => {
    try {
      setReport(await send('holiday-lights', 'GET'))
      setError(null)
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Could not load the holiday lights')
    }
  }, [])

  useEffect(() => {
    const first = window.setTimeout(() => void reload(), 0)
    const timer = window.setInterval(() => void reload(), REFRESH_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [reload])

  const run = useCallback(async (path: string, method: string, body?: unknown): Promise<HolidayReport | null> => {
    setBusy(true)
    try {
      const next = await send(path, method, body)
      setReport(next)
      setError(next.failed?.length ? `Could not reach ${next.failed.length === 1 ? 'one light' : `${next.failed.length} lights`}` : null)
      return next
    } catch (actionError) {
      setError(actionError instanceof Error ? actionError.message : 'That did not work')
      return null
    } finally {
      setBusy(false)
    }
  }, [])

  return {
    report,
    error,
    busy,
    reload,
    skipTonight: (skip: boolean) => run('holiday-lights/skip', 'POST', { skip }),
    allLights: (on: boolean) => run('holiday-lights/all', 'POST', { on }),
    save: (payload: unknown) => run('holiday-lights', 'PUT', payload),
    remove: (entityId: string) => run(`holiday-lights/members/${encodeURIComponent(entityId)}`, 'DELETE'),
  }
}

/**
 * Adds a light to the group. Exported for the new-device approval card: call it when someone taps
 * "Add to Holiday lights" on a device whose proposal has `festive: true`.
 */
export async function addToHolidayLights(entityId: string, name?: string): Promise<HolidayReport> {
  return send('holiday-lights/members', 'POST', { entityId, name: name ?? null })
}

/** Whether to offer "Add to Holiday lights" for a device just approved (festive, and not in the group yet). */
export async function holidayOffer(entityId: string, label: string, festive: boolean): Promise<boolean> {
  const params = new URLSearchParams({ entityId, label, festive: String(festive) })
  const response = await fetch(apiUrl(`holiday-lights/offer?${params}`), { signal: timeoutSignal(15_000) })
  if (!response.ok) return false
  const body: { offer?: boolean } = await response.json()
  return body.offer === true
}

export async function holidaySuggestions(): Promise<{ entityId: string; label: string }[]> {
  const response = await fetch(apiUrl('holiday-lights/suggestions'), { signal: timeoutSignal(15_000) })
  if (!response.ok) throw await responseError(response, 'Could not list lights')
  const body: { suggestions?: { entityId: string; label: string }[] } = await response.json()
  return body.suggestions ?? []
}

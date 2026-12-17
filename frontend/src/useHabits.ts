import { useCallback, useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'
import { cachedJson, invalidate } from './cachedFetch'

export interface DayCount { date: string; count: number }

export interface HabitsReport {
  fridge: { today: number; perDay: DayCount[]; usual: number | null; busier: boolean } | null
  pantry: {
    onNow: boolean
    onForMin: number
    minutesToday: number
    longestTodayMin: number
    longSessions: number
    longMinutes: number
    rule: { id: string; enabled: boolean } | null
  } | null
  thermostat: {
    today: number
    week: number
    perDay: DayCount[]
    flipDays: number
    status: 'flip-flop' | 'ok' | 'steady'
    advice: string
    entityId: string
    mode: string
  } | null
}

export interface Battery { entityId: string; name: string; level: number; severity: 'critical' | 'low'; replacedOn: string | null }

const HABITS_TTL_MS = 5 * 60_000
const BATTERY_TTL_MS = 60_000

/** House habits (fridge, pantry, thermostat) and low batteries, refreshed every few minutes. */
export function useHabits() {
  const [habits, setHabits] = useState<HabitsReport | null>(null)
  const [batteries, setBatteries] = useState<Battery[] | null>(null)
  const [failed, setFailed] = useState(false)

  const load = useCallback(async (force = false) => {
    const [habitsResult, batteryResult] = await Promise.allSettled([
      cachedJson<HabitsReport>('insights/habits', 'insights/habits', HABITS_TTL_MS, { force }),
      cachedJson<{ batteries: Battery[] }>('insights/batteries', 'insights/batteries', BATTERY_TTL_MS, { force }),
    ])
    if (habitsResult.status === 'fulfilled') setHabits(habitsResult.value)
    if (batteryResult.status === 'fulfilled') setBatteries(batteryResult.value.batteries)
    setFailed(habitsResult.status === 'rejected' && batteryResult.status === 'rejected')
  }, [])

  useEffect(() => {
    const first = window.setTimeout(() => void load(), 0)
    const timer = window.setInterval(() => void load(), HABITS_TTL_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [load])

  const markReplaced = useCallback(async (entityId: string) => {
    const response = await fetch(apiUrl(`batteries/${encodeURIComponent(entityId)}/replaced`), { method: 'POST', signal: timeoutSignal(15_000) })
    if (!response.ok) throw await responseError(response, 'Could not mark it replaced')
    const body: { batteries: Battery[] } = await response.json()
    invalidate('insights/batteries')
    setBatteries(body.batteries)
  }, [])

  const reload = useCallback(() => {
    invalidate('insights/habits')
    return load(true)
  }, [load])

  return { habits, batteries, failed, markReplaced, reload }
}

/** What deserves a chip on Home right now; empty when all is well. */
export function attentionItems(habits: HabitsReport | null, batteries: Battery[] | null) {
  const items: { id: string; text: string; severity: 'warn' | 'critical' }[] = []
  const critical = (batteries ?? []).filter((battery) => battery.severity === 'critical' && !battery.replacedOn)
  if (critical.length === 1) items.push({ id: 'battery', text: `${critical[0].name} battery at ${critical[0].level}%`, severity: 'critical' })
  else if (critical.length > 1) items.push({ id: 'battery', text: `${critical.length} batteries nearly flat`, severity: 'critical' })
  if (habits?.thermostat?.status === 'flip-flop') items.push({ id: 'thermostat', text: `Thermostat switched heat/cool ${habits.thermostat.today}× today`, severity: 'warn' })
  if (habits?.pantry?.onNow && habits.pantry.onForMin >= habits.pantry.longMinutes) items.push({ id: 'pantry', text: `Pantry light on for ${habits.pantry.onForMin} min`, severity: 'warn' })
  if (habits?.fridge?.busier) items.push({ id: 'fridge', text: `Fridge opened ${habits.fridge.today}× today`, severity: 'warn' })
  return items
}

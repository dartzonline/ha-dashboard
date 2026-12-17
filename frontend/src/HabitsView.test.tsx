import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { clearCachedJson } from './cachedFetch'
import { HabitsView } from './HabitsView'

afterEach(() => {
  cleanup()
  clearCachedJson()
  vi.unstubAllGlobals()
})

const days = (counts: number[]) => counts.map((count, index) => ({ date: `2026-12-${String(10 + index).padStart(2, '0')}`, count }))

describe('HabitsView', () => {
  it('shows the kitchen, thermostat and batteries, turns on the pantry rule and marks a battery replaced', async () => {
    const calls: { url: string; method: string }[] = []
    let batteries = [{ entityId: 'sensor.guest_battery', name: 'Guest bedroom sensor', level: 10, severity: 'critical', replacedOn: null as string | null }]
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      calls.push({ url, method })
      if (url.includes('insights/habits')) return new Response(JSON.stringify({
        fridge: { today: 41, perDay: days([36, 37, 18, 12, 30, 41, 41]), usual: 33.5, busier: false },
        pantry: { onNow: false, onForMin: 0, minutesToday: 78, longestTodayMin: 11, longSessions: 0, longMinutes: 15, rule: null },
        thermostat: { today: 0, week: 4, perDay: days([0, 0, 2, 1, 1, 0, 0]), flipDays: 0, status: 'ok', advice: 'Switches between heat and cool now and then.', entityId: 'climate.t', mode: 'heat' },
      }))
      if (url.includes('insights/batteries')) return new Response(JSON.stringify({ batteries }))
      if (url.includes('insights/dropouts')) return new Response(JSON.stringify({ devices: [{ entityId: 'media_player.media_projector', name: 'Media Projector', dropouts: 7, perDay: 1, lastAt: '', usualHour: 3, ip: null, mac: null, hostname: null, kind: 'device' }] }))
      if (url.includes('rules/templates/pantry-light')) return new Response(JSON.stringify({ id: 'r1' }))
      if (url.includes('rules/r1/enabled')) return new Response(JSON.stringify({ id: 'r1', enabled: true }))
      if (url.includes('/replaced')) {
        batteries = [{ ...batteries[0], replacedOn: '2026-12-16' }]
        return new Response(JSON.stringify({ batteries }))
      }
      return new Response('{}', { status: 404 })
    }))
    render(<HabitsView />)
    expect(await screen.findByText(/fridge opens today · usually 34/)).toBeTruthy()
    expect(screen.getByText(/heat ↔ cool switches today · 4 this week/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Turn it off 2 min after the door closes' }))
    await waitFor(() => expect(calls.some((call) => call.method === 'PUT' && call.url.includes('rules/r1/enabled'))).toBe(true))
    expect(calls.find((call) => call.url.includes('rules/templates/pantry-light'))?.method).toBe('POST')

    // Batteries and flaky devices are the second screen.
    fireEvent.click(screen.getByRole('tab', { name: /Batteries & devices/ }))
    expect(await screen.findByText('Media Projector')).toBeTruthy()
    expect(screen.getByText(/Usually around 3:00/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Replaced' }))
    expect(await screen.findByText(/Marked replaced 2026-12-16/)).toBeTruthy()
  })
})

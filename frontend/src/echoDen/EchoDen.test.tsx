import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { EchoDen, type DenReport } from './EchoDen'

const card = (id: string, title: string) => ({ id, topic: 'Topic', value: '12', unit: 'kWh', title, detail: '', tone: 'plain' as const, bars: null, usual: null })
const report = (extra: Partial<DenReport> = {}): DenReport => ({
  timeZone: 'America/Chicago', night: false, den: { temperature: 70.6, unit: '°F' }, outside: { temperature: 64.7, sky: 'Cloudy' },
  alerts: [], cards: [card('energy', 'Less than usual'), card('fridge', 'Opened today')], ...extra,
})
let answer: DenReport | null

beforeEach(() => {
  vi.useFakeTimers({ now: new Date('2026-12-21T16:05:00Z') })
  answer = report()
  vi.stubGlobal('fetch', vi.fn(async () => { if (!answer) throw new Error('offline'); return new Response(JSON.stringify(answer)) }))
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })
const settle = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

it('shows the time, both temperatures and a card that changes by itself or with a tap', async () => {
  render(<EchoDen />)
  await settle()
  expect(screen.getByText('10:05')).toBeTruthy()
  expect(screen.getByText('71°')).toBeTruthy()
  expect(screen.getByText('Less than usual')).toBeTruthy()
  await settle(14_500)
  expect(screen.getByText('Opened today')).toBeTruthy()
  fireEvent.click(screen.getByText('Opened today'))
  expect(screen.getByText('Less than usual')).toBeTruthy()
})

it('keeps the last figures when the add-on stops answering, and says they are old', async () => {
  render(<EchoDen />)
  await settle()
  answer = null
  await settle(11 * 60_000)
  expect(screen.getByText('71°')).toBeTruthy()
  expect(screen.getByText(/Not updated for 1\d min/)).toBeTruthy()
})

it('shows only the clock and alerts at night', async () => {
  answer = report({ night: true, alerts: ['Laundry: water found'] })
  render(<EchoDen />)
  await settle()
  expect(screen.getByRole('alert').textContent).toContain('Laundry: water found')
  expect(screen.queryByText('Less than usual')).toBeNull()
})

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { clockLabel, hoursLabel, moneyLabel, scheduleSentence, seasonSentence, toPayload, type HolidayMember, type HolidayReport } from './holidayLights'
import { HolidayLightsView } from './HolidayLightsView'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const tree: HolidayMember = {
  entityId: 'switch.tree', name: null, schedule: { kind: 'sunset-time', on: null, off: '23:00' }, watts: null,
  label: 'Christmas tree', state: 'on', status: 'on', tonightOn: '2026-12-15T17:31:00', tonightOff: '2026-12-15T23:00:00', litAt: null,
  hoursTonight: 2.5, hoursSeason: 40, costTonight: 0.02, costSeason: 0.3, powerSensor: null, wattsNow: null, wattsUsed: 50, wattsSource: 'default',
}

function report(change: Partial<HolidayReport> = {}): HolidayReport {
  return {
    enabled: true, season: { enabled: true, start: '11-20', end: '01-06' }, inSeason: true, skipTonight: false, ratePerKwh: 0.15,
    members: [tree], totals: { hoursTonight: 2.5, costTonight: 0.02, costSeason: 0.3, on: 1 }, ...change,
  }
}

describe('holiday light wording', () => {
  it('says schedules the way people do', () => {
    expect(clockLabel('23:00')).toBe('11:00 pm')
    expect(clockLabel('00:30')).toBe('12:30 am')
    expect(scheduleSentence({ kind: 'sunset-sunrise' })).toBe('Sunset to sunrise')
    expect(scheduleSentence({ kind: 'sunset-time', off: '23:00' })).toBe('Sunset to 11:00 pm')
    expect(scheduleSentence({ kind: 'time-time', on: '17:00', off: '01:00' })).toBe('5:00 pm to 1:00 am')
    expect(seasonSentence({ enabled: true, start: '11-20', end: '01-06' })).toBe('Nov 20 – Jan 6')
    expect(seasonSentence(null)).toBe('Every night of the year')
    expect(hoursLabel(0.5)).toBe('30 min')
    expect(moneyLabel(0.004)).toBe('under 1¢')
    expect(moneyLabel(6.4)).toBe('$6.40')
  })

  it('sends only the times a schedule uses', () => {
    const payload = toPayload({ enabled: true, season: null, members: [{ entityId: 'switch.tree', name: '  ', schedule: { kind: 'sunset-sunrise', on: '17:00', off: '23:00' }, watts: null }] })
    expect(payload.members[0]).toEqual({ entityId: 'switch.tree', name: null, schedule: { kind: 'sunset-sunrise', on: null, off: null }, watts: null })
  })
})

describe('HolidayLightsView', () => {
  it('shows each light and skips tonight in one tap', async () => {
    const posts: unknown[] = []
    vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('holiday-lights/skip')) {
        posts.push(JSON.parse(String(init?.body)))
        return new Response(JSON.stringify(report({ skipTonight: true })))
      }
      if (url.endsWith('holiday-lights')) return new Response(JSON.stringify(report()))
      throw new Error(`Unexpected fetch: ${url}`)
    }))
    render(<HolidayLightsView onService={vi.fn(async () => undefined)} />)
    expect(await screen.findByText('Christmas tree')).toBeTruthy()
    expect(screen.getByText('Sunset to 11:00 pm')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Skip tonight/ }))
    await waitFor(() => expect(screen.getByText('Skipping tonight')).toBeTruthy())
    expect(posts).toEqual([{ skip: true }])
  })
})

import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ComfortView, type ComfortReport } from './ComfortView'
import { HomeLauncher } from './HomeLauncher'
import { HouseCheckCard } from './HouseCheckCard'
import { RuleSuggestions } from './RuleSuggestions'
import { SecurityPanel } from './SecurityPanel'
import { WearPanel } from './WearPanel'
import type { HAEntity } from './types'
import { lastHeardWords, type SilentDevice } from './useHouseChecks'

const LOCK = { entity_id: 'lock.patio', state: 'locked', attributes: { friendly_name: 'Patio Door' }, last_changed: '2026-12-15T05:22:58Z', last_updated: '2026-12-15T05:22:58Z' } as unknown as HAEntity
const SILENT = new Map<string, SilentDevice>([['lock.patio', { entityId: 'lock.patio', name: 'Patio Door', kind: 'lock', shown: 'locked', reason: 'contradiction', detail: 'Patio Door opened 2 h ago, but the lock never said it was unlocked.', lastHeard: '2026-12-15T05:22:58Z' }]])
const NOW = new Date('2026-12-22T22:00:00Z')

let sent: { path: string; method: string; body: unknown }[]
function serve(answers: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = String(url).split('api/')[1]
    sent.push({ path, method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : undefined })
    return new Response(JSON.stringify(answers[path] ?? {}), { status: path in answers ? 200 : 404 })
  }))
}
beforeEach(() => { sent = [] })
afterEach(() => vi.unstubAllGlobals())

describe('devices that stopped reporting', () => {
  it('never lets Home call the house locked', () => {
    const noop = () => {}
    const props = { entities: new Map([[LOCK.entity_id, LOCK]]), sections: [], now: NOW, onOpenMode: noop, onSelect: noop, onInspectSecurity: noop, onOpenClock: noop, energyMeterId: null, energyRatePerKwh: null }
    const { rerender } = render(<HomeLauncher {...props} />)
    expect(screen.getByText('All locked')).toBeTruthy()
    rerender(<HomeLauncher {...props} silent={SILENT} />)
    expect(screen.queryByText('All locked')).toBeNull()
    expect(screen.getByText('Patio Door not reporting')).toBeTruthy()
  })

  it('lists them with the reason in the security sheet', () => {
    render(<SecurityPanel entities={new Map([[LOCK.entity_id, LOCK]])} silent={SILENT} now={NOW} onInspect={() => {}} onOpenSection={() => {}} onClose={() => {}} />)
    expect(screen.queryByText('All doors closed and locked')).toBeNull()
    expect(screen.getByText(/opened 2 h ago/)).toBeTruthy()
  })

  it('says when it was last heard', () => {
    expect(lastHeardWords('2026-12-22T19:00:00Z', NOW.getTime())).toBe('last heard 3 h ago')
    expect(lastHeardWords('2026-12-15T12:00:00Z', NOW.getTime())).toBe('last heard Dec 15')
    expect(lastHeardWords(null)).toBe('not heard from')
  })
})

describe('the bedtime card', () => {
  const evening = { show: true, canFix: true, rows: [{ id: 'garage', status: 'todo' as const, label: 'Garage open', detail: '' }, { id: 'lights', status: 'ok' as const, label: 'Lights off', detail: '' }] }

  it('closes up only after a second tap, then shows the new check', async () => {
    serve({ 'actions/bedtime': { ...evening, canFix: false, rows: [], sent: 1, failures: [] } })
    const onChanged = vi.fn()
    render(<HouseCheckCard kind="bedtime" evening={evening} leaving={null} onChanged={onChanged} />)
    fireEvent.click(screen.getByRole('button', { name: /1 thing to check/ }))
    fireEvent.click(screen.getByRole('button', { name: /Lock up and turn everything off/ }))
    expect(sent).toEqual([])
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Tap again to confirm' })) })
    expect(sent).toEqual([{ path: 'actions/bedtime', method: 'POST', body: { confirm: true } }])
    expect(onChanged).toHaveBeenCalled()
  })
})

describe('suggested rules', () => {
  it('answers no and drops the suggestion', async () => {
    serve({ 'rule-suggestions': { suggestions: [{ id: 'off-light.a', title: 'Turn off Lamp after 10 minutes', because: 'Left on 3 days.' }] }, 'rule-suggestions/off-light.a/dismiss': { suggestions: [] } })
    const onAdded = vi.fn()
    render(<RuleSuggestions onAdded={onAdded} />)
    fireEvent.click(await screen.findByRole('button', { name: 'No thanks' }))
    await screen.findByText('No suggestions right now')
    expect(onAdded).not.toHaveBeenCalled()
  })
})

describe('comfort and wear', () => {
  const report: ComfortReport = {
    unit: '°F', reference: { label: 'Thermostat', current: 68.5 }, referenceFrozenSince: '2026-12-15', actions: [{ id: 'vent_open', label: 'Opened the vent' }],
    rooms: [{ entityId: 'sensor.media', label: 'Media', current: 68.6, offset: -8.5, parts: {}, status: 'cool', advice: 'Advice.', frozenSince: null, daily: [{ date: '2026-12-13', gap: -5.5 }, { date: '2026-12-15', gap: null }], changes: [] }],
  }

  it('says the comparison stopped when the thermostat froze, and logs a change', async () => {
    serve({ comfort: report, 'comfort/changes': { ...report, rooms: [{ ...report.rooms[0], changes: [{ id: 'a', label: 'Opened the vent', date: '2026-12-22', verdict: 'waiting', before: null, after: null }] }] } })
    render(<ComfortView />)
    expect(await screen.findByText(/hasn't sent a new reading since Dec 15/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'I changed something' }))
    fireEvent.click(screen.getByRole('button', { name: 'Opened the vent' }))
    await screen.findByText(/Too soon to tell/)
    expect(sent.at(-1)).toMatchObject({ method: 'POST', body: { entityId: 'sensor.media', action: 'vent_open' } })
  })

  it('shows what to fix this week', async () => {
    serve({ wear: { items: [{ id: 'b', kind: 'battery', status: 'act', name: 'Guest bedroom', headline: '10% left', advice: 'Change the battery this week.', trend: [], entityId: null }] } })
    render(<WearPanel />)
    await waitFor(() => expect(screen.getByText('Fix this week')).toBeTruthy())
  })
})

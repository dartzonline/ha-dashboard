import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { HomeNotices } from './HomeExtras'
import { LaundrySheet } from './LaundrySheet'
import { laundryNotice, laundryRunning } from './laundryWords'
import { StormPrepCard, StormPrepSheet } from './StormPrepCard'
import type { LaundryMachine, StormPrep } from './useHouseChecks'
import type { Advice } from './useMorningBrief'

const machine = (kind: 'washer' | 'dryer', status: LaundryMachine['status'], extra: Partial<LaundryMachine> = {}): LaundryMachine =>
  ({ id: `sensor.${kind}`, kind, name: kind === 'washer' ? 'Washer' : 'Dryer', status, detail: 'Finished 20 min ago', minutesLeft: null, late: false, ...extra })
const PREP: StormPrep = {
  show: true,
  weather: [{ id: 'wind:tonight', kind: 'wind', title: 'Windy tonight', severity: 'warning' }],
  rows: [
    { id: 'openings', status: 'todo', label: 'Close Garage', detail: '', byHand: false },
    { id: 'furniture', status: 'todo', label: 'Tie down patio furniture', detail: '', byHand: true },
  ],
}

let sent: { path: string; body: unknown }[]
function answer(body: unknown) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    sent.push({ path: String(url).split('api/')[1], body: init?.body ? JSON.parse(String(init.body)) : undefined })
    return new Response(JSON.stringify(body))
  }))
}
beforeEach(() => { sent = [] })
afterEach(() => vi.unstubAllGlobals())

describe('laundry', () => {
  it('puts a forgotten washer first and stays silent while nothing waits', () => {
    expect(laundryNotice([machine('washer', 'running'), machine('dryer', 'idle')])).toBeNull()
    expect(laundryNotice([machine('washer', 'waiting', { late: true, detail: 'Finished 2 hours ago' }), machine('dryer', 'waiting')])).toEqual({ text: 'Laundry still in the washer · finished 2 hours ago', late: true })
    expect(laundryRunning([machine('dryer', 'running', { minutesLeft: 35 })])).toBe('Dryer · 35 min left')
  })

  it('closes once the last load is emptied', async () => {
    answer({ machines: [machine('washer', 'idle')] })
    const onClose = vi.fn()
    render(<LaundrySheet machines={[machine('washer', 'waiting'), machine('dryer', 'running')]} onChanged={() => {}} onClose={onClose} />)
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: /I emptied it/ })) })
    expect(sent).toEqual([{ path: 'laundry/sensor.washer/emptied', body: undefined }])
    expect(onClose).toHaveBeenCalled()
  })

  it('never pushes the list on Home past three rows', () => {
    const forecast = ['a', 'b'].map((id) => ({ id, title: `Weather ${id}`, severity: 'warning' }) as Advice)
    const attention = ['c', 'd'].map((id) => ({ id, text: `House ${id}`, severity: 'warn' as const }))
    render(<HomeNotices laundry={{ text: 'Washer is done', late: false, onOpen: () => {} }} attention={attention} forecast={forecast} onOpenHabits={() => {}} onOpenForecast={() => {}} />)
    expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual(['Washer is done', 'House c', 'Weather a'])
  })
})

describe('storm prep', () => {
  it('opens from the card', () => {
    const onOpen = vi.fn()
    render(<StormPrepCard prep={PREP} onOpen={onOpen} />)
    fireEvent.click(screen.getByRole('button', { name: /2 things to do.*Windy tonight/ }))
    expect(onOpen).toHaveBeenCalled()
  })

  it('lets only the rows done by hand be ticked', async () => {
    answer(PREP)
    const onChanged = vi.fn()
    render(<StormPrepSheet prep={PREP} onChanged={onChanged} onClose={() => {}} />)
    expect(screen.getAllByRole('checkbox')).toHaveLength(1)
    await act(async () => { fireEvent.click(screen.getByRole('checkbox', { name: /Tie down/ })) })
    expect(sent).toEqual([{ path: 'storm/furniture', body: { done: true } }])
    expect(onChanged).toHaveBeenCalledWith(PREP)
  })
})

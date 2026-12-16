import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { HouseLogView } from './HouseLogView'
import { InboxBanner, InboxButton } from './Inbox'
import type { HAEntity } from './types'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const AT = new Date(Date.now() - 15 * 60_000).toISOString()
const garage = {
  id: 'g1', source: 'house watch', title: 'Garage open after dark', message: 'Open 15 min', severity: 'critical',
  entityId: 'cover.garage', count: 2, created: AT, updated: AT, doneAt: null, acknowledged: false,
}
const bins = { ...garage, id: 'b1', source: 'bins', title: 'Trash out tonight', message: 'Pickup is tomorrow.', severity: 'info', entityId: null, count: 1 }

function stubInbox() {
  const calls: { url: string; method: string }[] = []
  let open = [garage, bins]
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    calls.push({ url, method })
    if (url.endsWith('/done')) open = open.filter((item) => !url.includes(`/${item.id}/`))
    const counts = { open: open.length, critical: open.filter((item) => item.severity === 'critical').length, banner: 0 }
    if (url.endsWith('inbox/count')) {
      const banner = open.filter((item) => item.severity === 'critical' && !calls.some((call) => call.url.endsWith(`${item.id}/ack`)))
      return new Response(JSON.stringify({ ...counts, banner: banner.length, bannerItems: banner }))
    }
    if (method === 'POST') return new Response(JSON.stringify({ counts }))
    return new Response(JSON.stringify({ open, done: [], counts }))
  }))
  return calls
}

describe('Inbox', () => {
  it('shows the open count, groups by severity, and marks items done', async () => {
    const calls = stubInbox()
    const entities = new Map<string, HAEntity>([['cover.garage', { entity_id: 'cover.garage', state: 'open', attributes: { friendly_name: 'Garage door' }, last_changed: AT, last_updated: AT }]])
    render(<InboxButton entities={entities} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Inbox, 2 open' }))
    expect(await screen.findByText('Needs attention now')).toBeTruthy()
    expect(screen.getByText('For your information')).toBeTruthy()
    fireEvent.click(screen.getByText('Garage open after dark'))
    expect(screen.getByText(/Garage door · going on for 15 min/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Mark "Trash out tonight" done' }))
    await waitFor(() => expect(screen.queryByText('Trash out tonight')).toBeNull())
    expect(calls.some((call) => call.method === 'POST' && call.url.endsWith('inbox/b1/done'))).toBe(true)
  })

  it('keeps a critical banner up until Got it', async () => {
    const calls = stubInbox()
    render(<InboxBanner />)
    expect(await screen.findByRole('alert')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Got it' }))
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
    expect(calls.some((call) => call.url.endsWith('inbox/g1/ack'))).toBe(true)
  })
})

describe('HouseLogView', () => {
  it('lists events as sentences and filters to an entity when tapped', async () => {
    const urls: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
      urls.push(String(input))
      return new Response(JSON.stringify({
        day: null, days: [], filters: [],
        events: [{ at: new Date().toISOString(), entityId: 'binary_sensor.patio_door', name: 'Patio door', kind: 'door', from: 'off', to: 'on', text: 'Patio door opened' }],
      }))
    }))
    render(<HouseLogView />)
    fireEvent.click(await screen.findByText('Patio door opened'))
    await waitFor(() => expect(urls.some((url) => url.includes('entity=binary_sensor.patio_door'))).toBe(true))
    expect(await screen.findByRole('button', { name: 'Stop showing only Patio door' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Locks' }))
    await waitFor(() => expect(urls.some((url) => url.includes('filter=locks'))).toBe(true))
  })
})

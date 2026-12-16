import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { RulesView } from './RulesView'
import type { HAEntity } from './types'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const entities = new Map<string, HAEntity>([
  ['binary_sensor.kitchen_pantry_door_door', { entity_id: 'binary_sensor.kitchen_pantry_door_door', state: 'off', attributes: { friendly_name: 'Pantry door', device_class: 'door' }, last_changed: '', last_updated: '' }],
  ['light.smart_wi_fi_switch_2', { entity_id: 'light.smart_wi_fi_switch_2', state: 'on', attributes: { friendly_name: 'Pantry light' }, last_changed: '', last_updated: '' }],
])

const rule = {
  id: 'r1', name: 'Pantry light off', enabled: false,
  trigger: { type: 'state', entityId: 'binary_sensor.kitchen_pantry_door_door', to: 'off', forMinutes: 2 },
  conditions: [], actions: [{ type: 'service', entityId: 'light.smart_wi_fi_switch_2', service: 'turn_off' }],
  lastRun: null, broken: null, waitingUntil: null,
}

function json(body: unknown) {
  return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } }))
}

describe('RulesView', () => {
  it('lists rules as sentences and switches one on', async () => {
    const calls: { url: string; method: string; body?: string }[] = []
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
      calls.push({ url: String(url), method: init?.method ?? 'GET', body: init?.body as string | undefined })
      if (String(url).endsWith('/api/rules')) return json({ rules: [rule], maxRules: 100, settings: { departureCheck: true } })
      if (String(url).endsWith('/rules/activity')) return json({ activity: [], messages: [] })
      if (String(url).endsWith('/presence')) return json({ people: [], anyoneHome: false, events: [], lastArrival: null, lastDeparture: null, settings: { departureCheck: true } })
      if (String(url).endsWith('/rules/templates')) return json({ templates: [] })
      if (String(url).endsWith('/rules/r1/enabled')) return json({ ...rule, enabled: true })
      return json({})
    }))
    render(<RulesView entities={entities} />)
    expect(await screen.findByText('When Pantry door is closed for 2 minutes, turn off Pantry light.')).toBeTruthy()
    expect(screen.getByText('Never ran')).toBeTruthy()
    fireEvent.click(screen.getByRole('switch', { name: 'Pantry light off off' }))
    await waitFor(() => expect(calls.some((call) => call.url.endsWith('/rules/r1/enabled') && call.method === 'PUT' && call.body === '{"enabled":true}')).toBe(true))
  })
})

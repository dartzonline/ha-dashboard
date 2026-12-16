import { describe, expect, it } from 'vitest'
import { staleTiles, withDiscovered } from './useDiscovery'
import type { DashboardSection } from './types'

const sections: DashboardSection[] = [{ id: 'lights', label: 'Lights', tiles: [
  { entityId: 'light.gone', label: 'Gone', kind: 'toggle', icon: 'lamp' },
  { entityId: 'light.flaky', label: 'Flaky', kind: 'toggle', icon: 'lamp' },
  { entityId: 'light.ok', label: 'Ok', kind: 'toggle', icon: 'lamp' },
] }]

describe('stale tiles', () => {
  it('asks about missing devices at once when gone before watching, offline ones after a week', () => {
    const entities = new Map([['light.flaky', { state: 'unavailable' }], ['light.ok', { state: 'on' }]])
    const now = 30 * 86_400
    expect(staleTiles(sections, entities, { offline: { 'light.flaky': now - 86_400 }, keep: {} }, now).map((t) => t.entityId)).toEqual(['light.gone'])
    expect(staleTiles(sections, entities, { offline: { 'light.flaky': now - 8 * 86_400 }, keep: { 'light.gone': now + 1 } }, now).map((t) => t.entityId)).toEqual(['light.flaky'])
  })

  it('hides removed tiles', () => {
    expect(withDiscovered(sections, [], ['light.gone'])[0].tiles.map((t) => t.entityId)).toEqual(['light.flaky', 'light.ok'])
  })
})

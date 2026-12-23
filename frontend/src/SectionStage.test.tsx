import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { climateLight, houseStory, laundryLight } from './houseStage'
import { NowPlaying } from './HomeExtras'
import { LaundryStage, SecurityStage } from './SectionStage'
import type { HAEntity } from './types'
import type { LaundryMachine, SilentDevice } from './useHouseChecks'

const entity = (entity_id: string, state: string, attributes: Record<string, unknown> = {}) => ({ entity_id, state, attributes, last_changed: '2026-12-22T10:00:00Z', last_updated: '2026-12-22T10:00:00Z' }) as unknown as HAEntity
const house = (...extra: HAEntity[]) => new Map([entity('lock.front_door', 'locked'), ...extra].map((item) => [item.entity_id, item]))
const NONE = new Map<string, SilentDevice>()
const silentLock = new Map<string, SilentDevice>([['lock.front_door', { entityId: 'lock.front_door', name: 'Front door', kind: 'lock', shown: 'locked', reason: 'hub', detail: '', lastHeard: null }]])
const machine = (change: Partial<LaundryMachine>): LaundryMachine => ({ id: 'w', kind: 'washer', name: 'Washer', status: 'idle', detail: 'Off', minutesLeft: null, late: false, ...change })

beforeEach(() => { vi.stubGlobal('fetch', vi.fn(async () => new Response('{}'))) })
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('the house picture', () => {
  it('is unlit when everything is closed and locked', () => {
    expect(houseStory(house(), NONE)).toMatchObject({ light: 'off', garage: 'closed', door: 'closed', title: 'Closed and locked' })
  })

  it('is red with the garage and door drawn open, and names them', () => {
    const story = houseStory(house(entity('cover.garage', 'open', { friendly_name: 'Garage' }), entity('binary_sensor.main_door', 'on', { device_class: 'door', friendly_name: 'Main door' })), NONE)
    expect(story).toMatchObject({ light: 'danger', garage: 'open', door: 'open', title: '2 open', detail: 'Garage, Main door' })
  })

  it('never calls the house locked while a lock is not reporting', () => {
    expect(houseStory(house(), silentLock)).toMatchObject({ light: 'warn', door: 'unsure', title: 'Check 1 door' })
    const both = houseStory(house(entity('cover.garage', 'open', { friendly_name: 'Garage' })), silentLock)
    expect(both.light).toBe('danger')
    expect(both.detail).toContain('1 not reporting')
    expect(houseStory(new Map(), NONE).title).not.toContain('locked')
  })

  it('mentions inside doors and the car without lighting the house for them', () => {
    const story = houseStory(house(entity('binary_sensor.pantry_door', 'on', { device_class: 'door' }), entity('lock.car', 'unlocked')), NONE)
    expect(story).toMatchObject({ light: 'off', detail: '1 lock · 1 inside door open · car unlocked' })
  })

  it('lights the lantern and the garden wall with the lights the panel calls by those names', () => {
    expect(houseStory(house(entity('light.zooz_double_switch_relay', 'on')), NONE)).toMatchObject({ porch: true, yard: false, lit: true })
    expect(houseStory(house(entity('switch.outdoor_outlet_porch', 'on')), NONE)).toMatchObject({ porch: false, yard: true, lit: false })
  })

  it('says it in words that open the details', () => {
    const open = vi.fn()
    render(<SecurityStage entities={house()} silent={silentLock} onInspect={open} />)
    fireEvent.click(screen.getByRole('button', { name: /Check 1 door/ }))
    expect(open).toHaveBeenCalled()
  })
})

it('lights the climate only while the system works', () => {
  const light = (hvac_action: string) => climateLight(entity('climate.main', 'heat', { hvac_action })).light
  expect([light('heating'), light('cooling'), light('idle')]).toEqual(['heat', 'cool', 'off'])
})

it('puts a waiting load before a running one, and a late one before both', () => {
  const running = machine({ id: 'd', kind: 'dryer', name: 'Dryer', status: 'running', detail: 'about 20 min left' })
  expect([laundryLight([machine({})]), laundryLight([machine({}), running]), laundryLight([machine({ status: 'waiting' }), running]), laundryLight([machine({ status: 'waiting', late: true }), running])]).toEqual(['off', 'cool', 'good', 'warn'])
  render(<LaundryStage machines={[machine({ status: 'waiting' }), running]} onOpen={() => {}} />)
  expect(screen.getByText('Washer is done')).toBeTruthy()
  expect(screen.getByText('about 20 min left')).toBeTruthy()
})

it('fetches cover art through the panel, never from the path only Home Assistant can serve', () => {
  const player = entity('media_player.den', 'playing', { media_title: 'A song', entity_picture: '/api/media_player_proxy/x?token=y' })
  const { container } = render(<NowPlaying entities={new Map([[player.entity_id, player]])} onService={async () => {}} />)
  const sources = Array.from(container.querySelectorAll('img'), (image) => image.getAttribute('src'))
  expect(sources).toHaveLength(2)
  for (const source of sources) expect(source).toContain('entity-picture/media_player.den')
})

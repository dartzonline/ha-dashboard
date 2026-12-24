import { cleanup, render } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { adguardStory, batteryStory, comfortStory, fridgeStory, lightsStory, purifierStory } from './pageStories'
import type { HAEntity } from './types'
import { HouseArt } from './ui/DeviceArt'

const house = (...items: [string, string, Record<string, unknown>?][]) => new Map(items.map(([entity_id, state, attributes = {}]) => [entity_id, { entity_id, state, attributes } as unknown as HAEntity]))
afterEach(cleanup)

it('lights the windows of the rooms whose lights are on', () => {
  const entities = house(['light.a', 'on', { friendly_name: 'Media room' }], ['light.b', 'on', { friendly_name: 'Nursery clock' }], ['light.c', 'off', { friendly_name: 'Pantry' }], ['light.d', 'on', { friendly_name: 'Porch' }])
  const story = lightsStory(entities, [...entities.keys()])
  expect([story.lit, story.porch, story.garageLight, story.title, story.light]).toEqual([['wing'], true, false, '3 on', 'lamp'])
  expect(lightsStory(house(), []).title).toBe('All off')
  const { container } = render(<HouseArt lit={story.lit} />)
  expect(container.querySelectorAll('.art-glass.is-lit')).toHaveLength(1)
})

it('says how far apart the rooms are and leaves out silent ones', () => {
  const story = comfortStory([{ label: 'Office', current: 60, frozenSince: null }, { label: 'Nursery', current: 75, frozenSince: null }, { label: 'Guest', current: 90, frozenSince: '2026-01-01' }], 70)
  expect([story.title, story.windows, story.detail]).toEqual(['15° apart', 'cool', 'Warmest: Nursery 75° · coolest: Office 60°'])
  expect(comfortStory([], 70).title).toBe('No readings')
})

it('finds the lowest battery but not a phone', () => {
  const battery = { device_class: 'battery' }
  const story = batteryStory(house(['sensor.phone_battery', '3', { ...battery, friendly_name: 'My Phone Battery' }], ['sensor.door_battery', '12', { ...battery, friendly_name: 'Door Battery' }], ['sensor.x_battery', 'unknown', battery]))
  expect([story.percent, story.detail, story.light]).toEqual([12, 'Door', 'danger'])
  expect(batteryStory(house()).percent).toBeNull()
})

it('says plainly when a device is missing', () => {
  const none = house()
  expect([fridgeStory(none).title, adguardStory(none).title, purifierStory(none).detail]).toEqual(['Fridge not reporting', 'Not linked', 'No purifier reporting'])
  expect(purifierStory(house(['sensor.air_hepa_filter_life', '0'], ['fan.air', 'off'])).title).toBe('Change the air filter')
  expect(fridgeStory(house(['binary_sensor.refrigerator_door', 'on'])).open).toBe(true)
})

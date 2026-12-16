import { describe, expect, it } from 'vitest'
import { clockWords, ranWords, ruleSentence, servicesFor, stateChoices } from './ruleSentence'
import type { HAEntity } from './types'

function entity(entity_id: string, friendly_name: string, attributes: Record<string, unknown> = {}): HAEntity {
  return { entity_id, state: 'off', attributes: { friendly_name, ...attributes }, last_changed: '', last_updated: '' }
}

const entities = new Map<string, HAEntity>([
  ['binary_sensor.kitchen_pantry_door_door', entity('binary_sensor.kitchen_pantry_door_door', 'pantry door Door', { device_class: 'door' })],
  ['light.smart_wi_fi_switch_2', entity('light.smart_wi_fi_switch_2', 'pantry light')],
  ['cover.ratgdov25i_8e54c8_door', entity('cover.ratgdov25i_8e54c8_door', 'Garrage Gate Door', { device_class: 'garage' })],
  ['lock.living_room_front_door', entity('lock.living_room_front_door', 'Front Door')],
])

describe('ruleSentence', () => {
  it('reads a door rule as a sentence', () => {
    expect(ruleSentence({
      trigger: { type: 'state', entityId: 'binary_sensor.kitchen_pantry_door_door', to: 'off', forMinutes: 2 },
      conditions: [],
      actions: [{ type: 'service', entityId: 'light.smart_wi_fi_switch_2', service: 'turn_off' }],
    }, entities)).toBe('When Pantry door is closed for 2 minutes, turn off Pantry light.')
  })

  it('joins conditions and several actions', () => {
    expect(ruleSentence({
      trigger: { type: 'state', entityId: 'cover.ratgdov25i_8e54c8_door', to: 'closed', forMinutes: 0 },
      conditions: [{ type: 'time', after: '21:00', before: '05:00' }],
      actions: [{ type: 'wait', minutes: 1 }, { type: 'service', entityId: 'lock.living_room_front_door', service: 'lock' }],
    }, entities)).toBe('When Garrage Gate Door is closed and it is between 9:00 pm and 5:00 am, wait 1 minute and lock Front Door.')
  })

  it('words sun, presence and weekday triggers', () => {
    const base = { conditions: [], actions: [{ type: 'panel' as const, message: 'Hi' }] }
    expect(ruleSentence({ ...base, trigger: { type: 'sun', event: 'sunset', offsetMinutes: -30 } }, entities)).toBe('When it is 30 minutes before sunset, show "Hi" on the panel.')
    expect(ruleSentence({ ...base, trigger: { type: 'presence', event: 'first_home' } }, entities)).toBe('When the first person gets home, show "Hi" on the panel.')
    expect(ruleSentence({ ...base, trigger: { type: 'time', at: '07:15', weekdays: [0, 1, 2, 3, 4] } }, entities)).toBe('When it is 7:15 am on weekdays, show "Hi" on the panel.')
  })
})

describe('safety in the pickers', () => {
  it('never offers opening a garage or unlocking', () => {
    expect(servicesFor('cover.ratgdov25i_8e54c8_door', entities.get('cover.ratgdov25i_8e54c8_door')).map((item) => item.service)).toEqual(['close_cover'])
    expect(servicesFor('lock.living_room_front_door').map((item) => item.service)).toEqual(['lock'])
  })

  it('names door states open and closed', () => {
    expect(stateChoices('binary_sensor.kitchen_pantry_door_door', entities.get('binary_sensor.kitchen_pantry_door_door'))).toEqual([{ value: 'on', label: 'open' }, { value: 'off', label: 'closed' }])
  })
})

describe('time words', () => {
  it('formats clocks and last ran', () => {
    expect(clockWords('00:05')).toBe('12:05 am')
    expect(clockWords('13:30')).toBe('1:30 pm')
    const now = Date.UTC(2026, 11, 15, 18, 0)
    expect(ranWords(null, now)).toBe('Never ran')
    expect(ranWords(now / 1000 - 20, now)).toBe('Just now')
    expect(ranWords(now / 1000 - 600, now)).toBe('10 min ago')
  })
})

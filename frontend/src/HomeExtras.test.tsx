import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { attentionItems } from './useHabits'
import { NowPlaying, QuickScenes } from './HomeExtras'
import { buildRooms } from './homeData'
import { NightClock } from './NightClock'
import { isNightClockHour, nightOpenings, useIdle } from './nightHours'
import type { RegistrySnapshot } from './entityClassifier'
import type { HAEntity } from './types'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

function entity(entity_id: string, state: string, attributes: Record<string, unknown> = {}): HAEntity {
  return { entity_id, state, attributes: { friendly_name: entity_id, ...attributes }, last_changed: '', last_updated: '' }
}

const map = (...items: HAEntity[]) => new Map(items.map((item) => [item.entity_id, item]))
const meta = (areaId: string | null, category: string | null = null) => ({ areaId, category, disabled: false, hidden: false, deviceId: null })

describe('room cards', () => {
  it('groups lights, temperature and open doors by area, lit rooms first, skipping config switches', () => {
    const entities = map(
      entity('light.kitchen', 'off'), entity('sensor.kitchen_temp', '71.4', { device_class: 'temperature', unit_of_measurement: '°F' }),
      entity('light.den_lamp', 'on'), entity('binary_sensor.den_window', 'on', { device_class: 'window' }),
      entity('switch.fridge_express', 'off'), entity('sensor.attic_power', '3'),
    )
    const registry: RegistrySnapshot = {
      areas: { kitchen: 'Kitchen', den: 'Den', attic: 'Attic' },
      entities: {
        'light.kitchen': meta('kitchen'), 'sensor.kitchen_temp': meta('kitchen'), 'light.den_lamp': meta('den'),
        'binary_sensor.den_window': meta('den'), 'switch.fridge_express': meta('kitchen', 'config'), 'sensor.attic_power': meta('attic'),
      },
    }
    const rooms = buildRooms(entities, registry)
    expect(rooms.map((room) => room.name)).toEqual(['Den', 'Kitchen'])
    expect(rooms[0].open.map((item) => item.entity_id)).toEqual(['binary_sensor.den_window'])
    expect(rooms[1].temperature).toBe(71.4)
    expect(rooms[1].switches).toEqual([])
  })
})

describe('quick scenes and now playing', () => {
  it('runs a scene in one tap and leaves kiosk scripts and Night Mode out', async () => {
    const onService = vi.fn(async () => undefined)
    const sections = [{ id: 'scenes', label: 'Scenes', tiles: [
      { entityId: 'scene.movie', label: 'Movie', kind: 'sensor' as const, icon: 'moon' },
      { entityId: 'script.kiosk_next_slide', label: 'Next', kind: 'sensor' as const, icon: 'moon' },
      { entityId: 'script.night_mode', label: 'Night mode', kind: 'sensor' as const, icon: 'moon' },
    ] }]
    render(<QuickScenes sections={sections} entities={map(entity('scene.movie', 'scening'), entity('script.kiosk_next_slide', 'off'), entity('script.night_mode', 'off'))} onService={onService} />)
    expect(screen.queryByText('Next')).toBeNull()
    expect(screen.queryByText('Night mode')).toBeNull()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Movie' })) })
    expect(onService).toHaveBeenCalledWith('scene', 'turn_on', { entity_id: 'scene.movie' })
    expect(screen.getByRole('button', { name: 'Done' })).toBeTruthy()
  })

  it('shows what is playing with pause and volume, but not the Hatch sound machine', () => {
    const onService = vi.fn(async () => undefined)
    render(<NowPlaying entities={map(
      entity('media_player.hatch_speaker', 'playing', { media_title: 'White noise' }),
      entity('media_player.living_tv', 'playing', { media_title: 'Planet Earth', media_series_title: 'Episode 2', volume_level: 0.3, friendly_name: 'Living TV' }),
    )} onService={onService} />)
    expect(screen.queryByText('White noise')).toBeNull()
    expect(screen.getByText('Planet Earth')).toBeTruthy()
    expect(screen.getByLabelText('Volume 30%')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(onService).toHaveBeenCalledWith('media_player', 'media_play_pause', { entity_id: 'media_player.living_tv' })
  })
})

describe('attention chips', () => {
  it('names a flat battery, a flip-flopping thermostat and a pantry light left on', () => {
    const items = attentionItems(
      { fridge: null, pantry: { onNow: true, onForMin: 22, minutesToday: 40, longestTodayMin: 22, longSessions: 1, longMinutes: 15, rule: null }, thermostat: { today: 4, week: 5, perDay: [], flipDays: 1, status: 'flip-flop', advice: '', entityId: 'climate.t', mode: 'heat' } },
      [{ entityId: 'sensor.guest_battery', name: 'Guest bedroom sensor', level: 10, severity: 'critical', replacedOn: null }],
    )
    expect(items.map((item) => item.text)).toEqual(['Guest bedroom sensor battery at 10%', 'Thermostat switched heat/cool 4× today', 'Pantry light on for 22 min'])
    expect(attentionItems(null, [])).toEqual([])
  })
})

describe('night clock', () => {
  it('runs from midnight until 6 am only', () => {
    expect(isNightClockHour(new Date(2026, 11, 16, 0, 0))).toBe(true)
    expect(isNightClockHour(new Date(2026, 11, 16, 5, 59))).toBe(true)
    expect(isNightClockHour(new Date(2026, 11, 16, 6, 0))).toBe(false)
    expect(isNightClockHour(new Date(2026, 11, 16, 23, 30))).toBe(false)
  })

  it('lists what is open, and a tap on it wakes the panel without reaching what is underneath', () => {
    const entities = map(entity('lock.front', 'unlocked', { friendly_name: 'Front door' }), entity('cover.garage', 'closed'))
    expect(nightOpenings(entities, ['lock.front', 'cover.garage'])).toEqual(['Front door'])
    const underneath = vi.fn()
    function Harness() {
      const [idle, reset] = useIdle(1000)
      return (
        <>
          <button type="button" onClick={underneath}>Light</button>
          {idle && <NightClock now={new Date(2026, 11, 16, 3, 5)} outside={28} modeLabel="Night" openings={['Front door']} onWake={reset} />}
        </>
      )
    }
    vi.useFakeTimers()
    render(<Harness />)
    act(() => { vi.advanceTimersByTime(1100) })
    const clock = screen.getByRole('button', { name: /Tap to wake/ })
    expect(screen.getByText('Front door')).toBeTruthy()
    // A touch on the clock does not count as activity, so the clock is still there for the click.
    fireEvent.pointerDown(clock)
    expect(screen.getByRole('button', { name: /Tap to wake/ })).toBe(clock)
    fireEvent.click(clock)
    expect(underneath).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: /Tap to wake/ })).toBeNull()
  })
})

import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { VolvoView } from './VolvoView'
import type { HAEntity } from './types'

const CAR: Record<string, string> = {
  'sensor.volvo_xc60_battery': '42', 'sensor.volvo_xc60_charging_status': 'charging', 'sensor.volvo_xc60_charging_connection_status': 'connected',
  'sensor.volvo_xc60_estimated_charging_time': '90', 'sensor.volvo_xc60_car_connection': 'available', 'lock.volvo_xc60_lock': 'locked',
  'binary_sensor.volvo_xc60_window_front_left': 'off',
}
function show(changes: Record<string, string> = {}) {
  const states = Object.entries({ ...CAR, ...changes })
  const entities = new Map(states.map(([entity_id, state]) => [entity_id, { entity_id, state, attributes: { friendly_name: 'Volvo XC60 thing' }, last_changed: '2026-12-22T10:00:00Z', last_updated: '2026-12-22T10:00:00Z' } as unknown as HAEntity]))
  return render(<VolvoView entities={entities} onExpand={() => {}} />).container.querySelector('.device-stage') as HTMLElement
}

let listing: unknown
beforeEach(() => {
  listing = { car: { version: 7, cutout: true, width: 100, height: 60 } }
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => {
    if (init?.method === 'POST') listing = { car: { version: 8, cutout: true, width: 100, height: 60 } }
    return new Response(JSON.stringify(listing))
  }))
})
afterEach(() => vi.unstubAllGlobals())

describe('the lit car', () => {
  it('is green and breathing only while it charges', async () => {
    expect(show().className).toMatch(/light-good is-active/)
    expect(screen.getByText('1h 30m left')).toBeTruthy()
    expect((await screen.findByRole('img', { name: 'Volvo XC60' })).getAttribute('src')).toContain('pictures/car?v=7')
  })

  it('is unlit when parked, amber when low, and red with the reason when open', () => {
    const idle = { 'sensor.volvo_xc60_charging_status': 'idle', 'sensor.volvo_xc60_charging_connection_status': 'disconnected' }
    expect(show(idle).className).toMatch(/light-off$/)
    expect(show({ ...idle, 'sensor.volvo_xc60_battery': '9' }).className).toContain('light-warn')
    expect(show({ ...idle, 'binary_sensor.volvo_xc60_window_front_left': 'on' }).className).toContain('light-danger')
    expect(screen.getByRole('button', { name: '1 open' })).toBeTruthy()
  })

  it('claims nothing while the car is not reporting', () => {
    const silent = Object.fromEntries(Object.keys(CAR).map((id) => [id, 'unavailable']))
    expect(show(silent).className).toMatch(/light-off is-asleep/)
    expect(screen.getByText('No reading from the car')).toBeTruthy()
  })

  it('takes a picture when there is none', async () => {
    listing = { car: null }
    const stage = show()
    await screen.findByText('Add a picture')
    await act(async () => { fireEvent.change(stage.querySelector('input') as HTMLInputElement, { target: { files: [new File(['x'], 'car.png', { type: 'image/png' })] } }) })
    expect((await screen.findByRole('img', { name: 'Volvo XC60' })).getAttribute('src')).toContain('v=8')
  })
})

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { clearCachedJson } from './cachedFetch'
import { NetworkMap } from './NetworkMap'

afterEach(() => { cleanup(); clearCachedJson(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

const body = {
  counts: { wifi: 2, zwave: 1 },
  nodes: [
    { id: 'router', name: 'Router', kind: 'router', link: null, parent: null, area: null },
    { id: 'hub', name: 'Hub', kind: 'hub', link: 'wifi', parent: 'router', area: null },
    { id: 'tv', name: 'TV', kind: 'device', link: 'wifi', parent: 'router', area: null },
    { id: 'lock', name: 'Front lock', kind: 'device', link: 'zwave', parent: 'hub', area: 'Hall' },
  ],
}

it('lists each kind of connection, and says what a chosen device talks through', async () => {
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(body) } as Response)))
  render(<NetworkMap online />)
  expect(await screen.findByRole('img', { name: 'Map of 3 devices: 2 Wi-Fi and wired, 1 Z-Wave' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Zigbee/ })).toBeNull()

  fireEvent.click(screen.getByRole('button', { name: /Z-Wave/ }))
  expect(screen.queryByRole('button', { name: 'TV' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Front lock' }))
  expect(screen.getByText('Z-Wave · through Hub · Hall')).toBeTruthy()
})

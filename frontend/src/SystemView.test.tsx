import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { agoLabel, bytesLabel, historyLabel, versionLine, type SystemReport } from './systemStatus'
import { SystemView } from './SystemView'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const now = Date.now() / 1000

const REPORT: SystemReport = {
  headline: '2 things need attention',
  attention: [
    { id: 'updates', tab: 'updates', text: '1 update waiting: Hatch card' },
    { id: 'batteries', tab: 'devices', text: 'Low battery: Guest bedroom sensor (10%)' },
  ],
  checkedAt: now,
  versions: { addon: { version: '2.0.0', releasedOn: '2026-12-20' }, core: { installed: '2026.12.2', latest: '2026.12.2', updateAvailable: false }, supervisor: null, os: null },
  systemUpdates: [],
  updates: [{ entityId: 'update.hatch_card', name: 'Hatch card', installed: '1.9.0', latest: '1.23.1', kind: 'software' }],
  connection: { configured: true, connected: true, authFailed: false, statesOk: true },
  offline: { recent: [], longOffline: [] },
  batteries: [{ entityId: 'sensor.guest_bedroom_sensor_battery', name: 'Guest bedroom sensor', level: 10 }],
  recorder: { days: 10.2, oldest: now - 10.2 * 86400, short: true, hint: 'To keep 90 days, add recorder: purge_keep_days: 90' },
  discovery: { available: true, lastError: null, pending: 0, tiles: 2 },
  storage: { files: [{ name: 'discovery.json', bytes: 2048 }], ownBytes: 2048, totalBytes: 32e9, usedBytes: 10e9, freeBytes: 22e9 },
  loops: [{ name: 'house_watch', label: 'House watch', lastRun: now - 20, everySeconds: 60, late: false }],
}

describe('system wording', () => {
  it('formats sizes, ages and versions', () => {
    expect(bytesLabel(2048)).toBe('2.0 KB')
    expect(bytesLabel(500)).toBe('500 B')
    expect(agoLabel(null)).toBe('Not yet')
    expect(agoLabel(1000, 1000 * 1000 + 600_000)).toBe('10 min ago')
    expect(historyLabel(10.2)).toBe('10 days')
    expect(versionLine({ installed: '1', latest: '2', updateAvailable: true })).toBe('1 → 2 available')
  })
})

describe('SystemView', () => {
  it('leads with the headline and jumps to the tab a problem is on', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(REPORT))))
    render(<SystemView />)
    expect(await screen.findByText('2 things need attention')).toBeTruthy()
    expect(screen.getByText('Versions')).toBeTruthy()
    // History, disk and jobs are their own screen, so the overview fits a wall panel.
    fireEvent.click(screen.getByRole('tab', { name: /Storage & jobs/ }))
    expect(screen.getByText(/purge_keep_days/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Low battery/ }))
    expect(screen.getByText('10%')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: /Updates/ }))
    expect(screen.getByText('1.9.0 → 1.23.1')).toBeTruthy()
  })
})

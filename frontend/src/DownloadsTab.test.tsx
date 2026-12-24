import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { DownloadsTab } from './DownloadsTab'
import { downloadsModel, vpnNotice } from './downloadsModel'
import type { HAEntity } from './types'

const entity = (entity_id: string, state: string, attributes: Record<string, unknown> = {}) => ({ entity_id, state, attributes }) as unknown as HAEntity
const house = (vpn: string, status: string) => new Map([
  entity('binary_sensor.surfshark_vpn', vpn, { city: 'Springfield', country: 'Freedonia', ip: '203.0.113.7' }),
  entity('sensor.den_qbittorrent_status', status),
  entity('sensor.den_qbittorrent_all_time_download', '2', { unit_of_measurement: 'GiB' }),
  entity('switch.den_qbittorrent_alternative_speed', 'off'),
].map((item) => [item.entity_id, item]))
afterEach(cleanup)

it('shows the VPN and the torrents, and slows them on a tap', () => {
  const onService = vi.fn(async () => {})
  render(<DownloadsTab entities={house('on', 'downloading')} onService={onService} />)
  expect(screen.getByText('VPN on')).toBeTruthy()
  expect(screen.getByText('Seen as 203.0.113.7')).toBeTruthy()
  expect(screen.getByText('2.0 GB')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Slow down downloads' }))
  expect(onService).toHaveBeenCalledWith('switch', 'turn_on', { entity_id: 'switch.den_qbittorrent_alternative_speed' })
})

it('warns when torrents run without the VPN and keeps the address to itself', () => {
  const model = downloadsModel(house('off', 'seeding'))
  expect([model.exposed, model.ip]).toEqual([true, null])
  expect(vpnNotice(model)?.severity).toBe('critical')
  expect(vpnNotice(downloadsModel(house('off', 'idle')))?.severity).toBe('warn')
  expect(vpnNotice(downloadsModel(house('on', 'seeding')))).toBeNull()
  expect(vpnNotice(downloadsModel(new Map()))).toBeNull()
})

it('switches the VPN Wi-Fi between its places, and only when another one is tapped', async () => {
  const onService = vi.fn(() => Promise.reject(new Error('No answer')))
  const entities = house('on', 'idle').set('input_select.vpn_wifi_profile', entity('input_select.vpn_wifi_profile', 'cabin-vpn', { options: ['cabin-vpn', 'Cabin-IN'] }))
  render(<DownloadsTab entities={entities} onService={onService} />)
  const home = screen.getByRole('button', { name: /New York/ })
  expect(home.getAttribute('aria-pressed')).toBe('true')
  fireEvent.click(home)
  expect(onService).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: /India/ }))
  expect(onService).toHaveBeenCalledWith('input_select', 'select_option', { entity_id: 'input_select.vpn_wifi_profile', option: 'Cabin-IN' })
  expect(await screen.findByText('No answer')).toBeTruthy()
})

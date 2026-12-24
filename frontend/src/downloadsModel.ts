import type { HAEntity } from './types'

export const VPN_ENTITY = 'binary_sensor.surfshark_vpn'
const TRAFFIC = new Set(['downloading', 'seeding', 'up_down'])

export interface Downloads {
  /** 'silent' when Home Assistant has no word either way. */
  vpn: 'on' | 'off' | 'silent'
  place: string
  ip: string | null
  torrents: ((key: string) => HAEntity | undefined) | null
  /** Torrents are moving while the VPN is not on. */
  exposed: boolean
}

export function downloadsModel(entities: Map<string, HAEntity>): Downloads {
  const sensor = entities.get(VPN_ENTITY)
  const vpn = sensor?.state === 'on' ? 'on' : sensor?.state === 'off' ? 'off' : 'silent'
  const word = (value: unknown) => typeof value === 'string' && value !== 'None' ? value : ''
  // The integration names its entities after the room it was put in, so only the tail is fixed.
  const status = [...entities.keys()].find((id) => id.startsWith('sensor.') && id.endsWith('qbittorrent_status'))
  const torrents = status ? (key: string) => entities.get(status.replace(/status$/, key)) ?? entities.get(status.replace(/^sensor\./, 'switch.').replace(/status$/, key)) : null
  return {
    vpn,
    place: [word(sensor?.attributes.city), word(sensor?.attributes.country)].filter(Boolean).join(', '),
    // Off the VPN this would be the home's own address, which has no place on a wall.
    ip: vpn === 'on' ? word(sensor?.attributes.ip) || null : null,
    torrents,
    exposed: vpn !== 'on' && !!sensor && TRAFFIC.has(torrents?.('status')?.state ?? ''),
  }
}

export function vpnNotice(model: Downloads): { text: string; severity: 'warn' | 'critical' } | null {
  if (model.exposed) return { text: 'Torrents are running without the VPN', severity: 'critical' }
  return model.vpn === 'off' ? { text: 'VPN is off or not reporting', severity: 'warn' } : null
}

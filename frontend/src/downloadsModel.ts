import type { HAEntity } from './types'

export const VPN_ENTITY = 'binary_sensor.surfshark_vpn'
/** The household's pick of where its VPN Wi-Fi comes out; an automation in Home Assistant does the switching. */
export const WIFI_PROFILE = 'input_select.vpn_wifi_profile'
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

/** "Somewhere-IN" comes out in India. The profile with no country code at its end is the everyday one, New York. */
export function profilePlace(option: string): string {
  const code = /[-_ ]([A-Z]{2})$/.exec(option)?.[1]
  return (code && new Intl.DisplayNames('en', { type: 'region' }).of(code)) || 'New York'
}

export function wifiProfiles(entities: Map<string, HAEntity>): { option: string; place: string; picked: boolean }[] {
  const entity = entities.get(WIFI_PROFILE)
  const options = entity?.attributes.options
  if (!entity || entity.state === 'unavailable' || !Array.isArray(options)) return []
  return options.filter((option): option is string => typeof option === 'string').map((option) => ({ option, place: profilePlace(option), picked: option === entity.state }))
}

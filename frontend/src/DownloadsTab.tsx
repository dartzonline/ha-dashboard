import { useState } from 'react'
import { ArrowDownToLine, ArrowUpFromLine, Wifi } from 'lucide-react'
import type { HAEntity } from './types'
import { WIFI_PROFILE, downloadsModel, wifiProfiles } from './downloadsModel'
import { VpnArt } from './ui/PageArt'
import './DownloadsTab.css'

const WORDS: Record<string, string> = { idle: 'Idle', downloading: 'Downloading', seeding: 'Sharing', up_down: 'Downloading and sharing', connected: 'Connected', firewalled: 'Behind a firewall', disconnected: 'Disconnected' }
const SIZES: Record<string, number> = { B: 1, KiB: 1024, MiB: 1024 ** 2, GiB: 1024 ** 3, TiB: 1024 ** 4 }

function number(entity: HAEntity | undefined) {
  const value = Number(entity?.state)
  return entity && Number.isFinite(value) ? value : null
}

function size(entity: HAEntity | undefined) {
  const value = number(entity)
  if (value === null) return '—'
  let bytes = value * (SIZES[String(entity?.attributes.unit_of_measurement)] ?? 1)
  let step = 0
  while (bytes >= 1024 && step < 4) { bytes /= 1024; step += 1 }
  return `${bytes >= 100 || step === 0 ? Math.round(bytes) : bytes.toFixed(1)} ${['B', 'KB', 'MB', 'GB', 'TB'][step]}`
}

export function DownloadsTab({ entities, onService }: { entities: Map<string, HAEntity>; onService: (domain: string, service: string, data: Record<string, unknown>) => Promise<unknown> }) {
  const [problem, setProblem] = useState('')
  const [switching, setSwitching] = useState(false)
  const [wifiProblem, setWifiProblem] = useState('')
  const profiles = wifiProfiles(entities)
  const model = downloadsModel(entities)
  const { torrents } = model
  const slow = torrents?.('alternative_speed')
  const speed = (key: string) => {
    const entity = torrents?.(key)
    const value = number(entity)
    return value === null ? '—' : `${value >= 10 ? Math.round(value) : value.toFixed(1)} ${entity?.attributes.unit_of_measurement ?? ''}`
  }

  async function toggleSlow() {
    setProblem('')
    try {
      await onService('switch', slow?.state === 'on' ? 'turn_off' : 'turn_on', { entity_id: slow?.entity_id })
    } catch (error) {
      setProblem(error instanceof Error && error.message ? error.message : 'Could not change the speed limit.')
    }
  }

  async function pickWifi(option: string) {
    setWifiProblem('')
    setSwitching(true)
    try {
      await onService('input_select', 'select_option', { entity_id: WIFI_PROFILE, option })
    } catch (error) {
      setWifiProblem(error instanceof Error && error.message ? error.message : 'Could not switch the VPN Wi-Fi.')
    } finally {
      setSwitching(false)
    }
  }

  return (
    <div className="downloads">
      <section className={`glass glass-card downloads-vpn is-${model.exposed ? 'exposed' : model.vpn}`} aria-label="VPN">
        <span className="art-inline"><VpnArt state={model.exposed ? 'exposed' : model.vpn} /></span>
        <h3>{model.vpn === 'on' ? 'VPN on' : model.vpn === 'off' ? 'VPN off' : 'VPN not reporting'}</h3>
        <p>{model.exposed ? 'Torrents are running without it.'
          : model.vpn === 'on' ? model.place || 'Traffic goes through Surfshark.'
            : model.vpn === 'off' ? 'Surfshark is off, or the computer stopped reporting.'
              : 'Home Assistant has no VPN sensor reading.'}</p>
        {model.ip && <p className="network-ip">Seen as {model.ip}</p>}
        {profiles.length > 0 && (
          <div className="downloads-wifi" role="group" aria-label="VPN Wi-Fi">
            <h4><Wifi size={18} aria-hidden="true" />VPN Wi-Fi</h4>
            <div>
              {profiles.map(({ option, place, picked }) => (
                <button key={option} type="button" className="glass-pill" aria-pressed={picked} disabled={switching} onClick={() => { if (!picked) void pickWifi(option) }}>
                  <strong>{place}</strong><small>{option}</small>
                </button>
              ))}
            </div>
            {wifiProblem && <p className="network-notice is-warning" role="status">{wifiProblem}</p>}
          </div>
        )}
      </section>
      <section className="glass glass-card downloads-torrents" aria-label="Torrents">
        {torrents ? <>
          <h3>{WORDS[torrents('status')?.state ?? ''] ?? 'qBittorrent not answering'}</h3>
          <div className="downloads-speeds">
            <p><ArrowDownToLine size={20} aria-hidden="true" /><strong>{speed('download_speed')}</strong><small>Download</small></p>
            <p><ArrowUpFromLine size={20} aria-hidden="true" /><strong>{speed('upload_speed')}</strong><small>Upload</small></p>
          </div>
          <dl>
            <div><dt>Active</dt><dd>{number(torrents('active_torrents')) ?? '—'} of {number(torrents('all_torrents')) ?? '—'}</dd></div>
            <div><dt>Finished</dt><dd>{number(torrents('completed_torrents')) ?? '—'}</dd></div>
            <div><dt>With errors</dt><dd>{number(torrents('errored_torrents')) ?? '—'}</dd></div>
            <div><dt>Connection</dt><dd>{WORDS[torrents('connection_status')?.state ?? ''] ?? '—'}</dd></div>
            <div><dt>Downloaded in all</dt><dd>{size(torrents('all_time_download'))}</dd></div>
            <div><dt>Uploaded in all</dt><dd>{size(torrents('all_time_upload'))}</dd></div>
          </dl>
          {slow && <button type="button" className="glass-pill downloads-slow" aria-pressed={slow.state === 'on'} onClick={() => void toggleSlow()}>{slow.state === 'on' ? 'Slow speed is on' : 'Slow down downloads'}</button>}
          {problem && <p className="network-notice is-warning" role="status">{problem}</p>}
        </> : <p>Add the qBittorrent integration in Home Assistant to see downloads here.</p>}
      </section>
    </div>
  )
}

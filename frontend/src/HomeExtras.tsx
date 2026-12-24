import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Check, CloudAlert, DoorOpen, Lightbulb, Lock, Pause, Play, Thermometer, Tv, Volume1, Volume2, WashingMachine, X, ShieldAlert } from 'lucide-react'
import { apiUrl } from './api'
import { cachedJson, peekCached } from './cachedFetch'
import type { RegistrySnapshot } from './entityClassifier'
import { buildRooms, playingMedia, type Room } from './homeData'
import { friendlyName } from './entityNames'
import { icons } from './icons'
import type { DashboardSection, HAEntity } from './types'
import { useDialog } from './ui/useDialog'
import type { Advice } from './useMorningBrief'
import './HomeExtras.css'

type CallService = (domain: string, service: string, data: Record<string, unknown>) => Promise<unknown>

// --- Quick scenes ---------------------------------------------------------------------------

/** Scripts that drive the kiosk itself, or have their own button on Home: not "scenes" to tap. */
const NOT_A_SCENE = /^script\.(kiosk_|night_mode$)/

/** The Scenes page's scenes and scripts as one row of one-tap buttons on Home. */
export function QuickScenes({ sections, entities, onService }: { sections: DashboardSection[]; entities: Map<string, HAEntity>; onService: CallService }) {
  const [ran, setRan] = useState<string | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const tiles = (sections.find((section) => section.id === 'scenes')?.tiles ?? [])
    .filter((tile) => /^(scene|script)\./.test(tile.entityId) && !NOT_A_SCENE.test(tile.entityId) && entities.has(tile.entityId))
    .slice(0, 8)
  useEffect(() => {
    if (!ran) return
    const timer = window.setTimeout(() => setRan(null), 2500)
    return () => window.clearTimeout(timer)
  }, [ran])
  if (!tiles.length) return null
  return (
    <nav className="quick-scenes" aria-label="Quick scenes" data-swipe-ignore>
      {tiles.map((tile) => {
        const Icon = icons[tile.icon] ?? Play
        const domain = tile.entityId.split('.')[0]
        return (
          <button
            type="button"
            key={tile.entityId}
            className={`quick-scene${ran === tile.entityId ? ' is-done' : ''}${failed === tile.entityId ? ' is-failed' : ''}`}
            onClick={() => {
              setFailed(null)
              onService(domain, 'turn_on', { entity_id: tile.entityId }).then(() => setRan(tile.entityId), () => setFailed(tile.entityId))
            }}
          >
            <Icon size={18} aria-hidden="true" />
            <span>{ran === tile.entityId ? 'Done' : tile.label}</span>
          </button>
        )
      })}
    </nav>
  )
}

// --- Now playing ----------------------------------------------------------------------------

export function NowPlaying({ entities, onService }: { entities: Map<string, HAEntity>; onService: CallService }) {
  const players = playingMedia(entities)
  if (!players.length) return null
  return (
    <section className="now-playing-list" aria-label="Now playing">
      {players.slice(0, 2).map((player) => {
        const attributes = player.attributes
        const title = String(attributes.media_title ?? attributes.app_name ?? attributes.source ?? 'Playing')
        const detail = [attributes.media_artist, attributes.media_series_title, attributes.media_album_name].filter(Boolean).map(String)[0]
        const playing = player.state === 'playing'
        const volume = typeof attributes.volume_level === 'number' ? Math.round(attributes.volume_level * 100) : null
        const send = (service: string) => void onService('media_player', service, { entity_id: player.entity_id }).catch(() => undefined)
        // Home Assistant's own picture path needs its token, so the panel fetches it; the title makes a new track a new address.
        const cover = attributes.entity_picture ? apiUrl(`entity-picture/${player.entity_id}?t=${encodeURIComponent(title)}`) : null
        return (
          <article key={player.entity_id} className={`now-playing glass-card glass${playing ? ' is-playing' : ''}`}>
            {playing && cover && <img className="now-playing-glow" src={cover} alt="" aria-hidden="true" />}
            <span className="now-playing-art" aria-hidden="true">
              {cover ? <img src={cover} alt="" loading="lazy" /> : <Tv size={26} />}
            </span>
            <span className="now-playing-copy">
              <small>{friendlyName(player)}{playing ? '' : ' · paused'}</small>
              <strong>{title}</strong>
              {detail && <span>{detail}</span>}
            </span>
            <span className="now-playing-controls">
              <button type="button" aria-label="Volume down" onClick={() => send('volume_down')}><Volume1 size={20} aria-hidden="true" /></button>
              <button type="button" className="is-main" aria-label={playing ? 'Pause' : 'Play'} onClick={() => send('media_play_pause')}>{playing ? <Pause size={22} aria-hidden="true" /> : <Play size={22} aria-hidden="true" />}</button>
              <button type="button" aria-label="Volume up" onClick={() => send('volume_up')}><Volume2 size={20} aria-hidden="true" /></button>
              {volume !== null && <small className="reading" aria-label={`Volume ${volume}%`}>{volume}%</small>}
            </span>
          </article>
        )
      })}
    </section>
  )
}

// --- Notices --------------------------------------------------------------------------------

interface HomeNoticesProps {
  vpn?: { text: string; severity: string; onOpen: () => void }
  /** A finished load still in the machine; opens the laundry sheet. */
  laundry?: { text: string; late: boolean; onOpen: () => void }
  attention: { id: string; text: string; severity: 'warn' | 'critical' }[]
  forecast: Advice[]
  onOpenHabits: () => void
  onOpenForecast: (item: Advice) => void
}

/** What is worth acting on today: the house's own warnings, then the weather's. */
export function HomeNotices({ vpn, laundry, attention, forecast, onOpenHabits, onOpenForecast }: HomeNoticesProps) {
  const room = 3 - (laundry ? 1 : 0) - (vpn ? 1 : 0)
  const warnings = attention.slice(0, Math.max(1, room - Math.min(2, forecast.length)))
  return (
    <section className="home-notices" aria-label="Worth a look">
      <h2 className="glance-label">Worth a look</h2>
      {!vpn && !laundry && !attention.length && !forecast.length && <p className="home-notices-clear"><Check size={18} aria-hidden="true" />Nothing needs you right now.</p>}
      {vpn && (
        <div role="status" aria-label="VPN">
          <button type="button" className={`is-${vpn.severity}`} onClick={vpn.onOpen}><ShieldAlert size={17} aria-hidden="true" /><span>{vpn.text}</span></button>
        </div>
      )}
      {laundry && (
        <div role="status" aria-label="Laundry">
          <button type="button" className={laundry.late ? 'is-warn' : 'is-info'} onClick={laundry.onOpen}><WashingMachine size={17} aria-hidden="true" /><span>{laundry.text}</span></button>
        </div>
      )}
      {attention.length > 0 && (
        <div role="status" aria-label="Needs attention">
          {warnings.map((item) => (
            <button type="button" key={item.id} className={`is-${item.severity}`} onClick={onOpenHabits}><AlertTriangle size={17} aria-hidden="true" /><span>{item.text}</span></button>
          ))}
        </div>
      )}
      {forecast.length > 0 && (
        <div role="status" aria-label="Forecast heads-up">
          {forecast.slice(0, room - Math.min(warnings.length, room)).map((item) => (
            <button type="button" key={item.id} className={`is-${item.severity}`} onClick={() => onOpenForecast(item)}><CloudAlert size={17} aria-hidden="true" /><span>{item.title}</span></button>
          ))}
        </div>
      )}
    </section>
  )
}

// --- Live room cards ------------------------------------------------------------------------

const REGISTRY_KEY = 'registry'
const REGISTRY_TTL_MS = 5 * 60_000

function useRegistry() {
  const [registry, setRegistry] = useState<RegistrySnapshot | null>(() => peekCached<RegistrySnapshot>(REGISTRY_KEY, REGISTRY_TTL_MS) ?? null)
  useEffect(() => {
    const abort = new AbortController()
    cachedJson<RegistrySnapshot>(REGISTRY_KEY, REGISTRY_KEY, REGISTRY_TTL_MS, { signal: abort.signal }).then(setRegistry, () => undefined)
    return () => abort.abort()
  }, [])
  return registry
}

function RoomSheet({ room, onService, onClose }: { room: Room; onService: CallService; onClose: () => void }) {
  const ref = useDialog<HTMLElement>({ onClose })
  const toggles = [...room.lights, ...room.switches]
  return (
    <div className="detail-backdrop" role="presentation" onClick={onClose}>
      <section ref={ref} className="detail-sheet glass-strong room-sheet" role="dialog" aria-modal="true" aria-labelledby="room-sheet-title" onClick={(event) => event.stopPropagation()}>
        <div className="sheet-handle" aria-hidden="true" />
        <header>
          <span className="detail-icon"><Lightbulb size={24} aria-hidden="true" /></span>
          <div><p>Room</p><h2 id="room-sheet-title">{room.name}</h2></div>
          <button type="button" className="sheet-close" data-autofocus onClick={onClose} aria-label="Close"><X size={20} aria-hidden="true" /></button>
        </header>
        {room.temperature !== null && <p className="room-sheet-reading"><Thermometer size={18} aria-hidden="true" /><span className="reading">{Math.round(room.temperature)}{room.unit}</span></p>}
        {(room.open.length > 0 || room.unlocked.length > 0) && (
          <p className="room-sheet-alert"><DoorOpen size={18} aria-hidden="true" />{[...room.open.map((entity) => `${friendlyName(entity)} open`), ...room.unlocked.map((entity) => `${friendlyName(entity)} unlocked`)].join(' · ')}</p>
        )}
        {toggles.length ? (
          <ul className="room-sheet-list">
            {toggles.map((entity) => {
              const on = entity.state === 'on'
              const domain = entity.entity_id.split('.')[0]
              return (
                <li key={entity.entity_id}>
                  <button type="button" className={`room-toggle${on ? ' is-on' : ''}`} aria-pressed={on} onClick={() => void onService(domain, 'toggle', { entity_id: entity.entity_id }).catch(() => undefined)}>
                    <Lightbulb size={18} aria-hidden="true" />
                    <span>{friendlyName(entity)}</span>
                    <small>{on ? 'On' : 'Off'}</small>
                  </button>
                </li>
              )
            })}
          </ul>
        ) : <p className="habit-note">Nothing to switch in this room.</p>}
      </section>
    </div>
  )
}

export function RoomCards({ entities, onService }: { entities: Map<string, HAEntity>; onService: CallService }) {
  const registry = useRegistry()
  const rooms = useMemo(() => buildRooms(entities, registry), [entities, registry])
  const [openId, setOpenId] = useState<string | null>(null)
  const open = rooms.find((room) => room.id === openId) ?? null
  if (!rooms.length) return null
  return (
    <>
      <nav className="room-cards" aria-label="Rooms" data-swipe-ignore>
        {rooms.map((room) => {
          const on = room.lights.filter((light) => light.state === 'on').length
          const alert = room.open.length + room.unlocked.length
          return (
            <button type="button" key={room.id} className={`room-card${on ? ' is-lit' : ''}${alert ? ' is-alert' : ''}`} onClick={() => setOpenId(room.id)}>
              <span className="room-card-name">{room.name}</span>
              <span className="room-card-facts">
                {room.lights.length > 0 && <span><Lightbulb size={14} aria-hidden="true" />{on ? `${on} on` : 'Off'}</span>}
                {room.temperature !== null && <span><Thermometer size={14} aria-hidden="true" />{Math.round(room.temperature)}°</span>}
                {room.open.length > 0 && <span className="is-alert"><DoorOpen size={14} aria-hidden="true" />{room.open.length} open</span>}
                {room.unlocked.length > 0 && <span className="is-alert"><Lock size={14} aria-hidden="true" />Unlocked</span>}
              </span>
            </button>
          )
        })}
      </nav>
      {open && <RoomSheet room={open} onService={onService} onClose={() => setOpenId(null)} />}
    </>
  )
}

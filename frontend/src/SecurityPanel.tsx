import { ArrowRight, CircleHelp, DoorOpen, Droplets, Lock, ShieldCheck, Warehouse, Wrench, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { HAEntity, TileConfig } from './types'
import { friendlyName } from './entityNames'
import { lastHeardWords, type SilentDevice } from './useHouseChecks'
import { useDialog } from './ui/useDialog'
import './SecurityPanel.css'

interface SecurityPanelProps {
  entities: Map<string, HAEntity>
  onInspect: (tile: TileConfig) => void
  onOpenSection: () => void
  onClose: () => void
  now: Date
  /** Devices that stopped reporting: their shown state is not to be trusted. */
  silent?: ReadonlyMap<string, SilentDevice>
}

interface SecurityItem {
  entityId: string
  name: string
  state: string
  since: string
  icon: string
  /** Why it is listed, when the state alone does not say. */
  note?: string
  inspectable?: boolean
}

interface SecurityGroup {
  id: string
  title: string
  icon: LucideIcon
  tone: 'danger' | 'warn'
  items: SecurityItem[]
}

const NONE: ReadonlyMap<string, SilentDevice> = new Map()

const openDoorClasses = ['door', 'garage_door', 'window', 'opening']

function deviceClass(entity: HAEntity) {
  return String(entity.attributes.device_class ?? '')
}

function matchesDoorSignal(entity: HAEntity) {
  const klass = deviceClass(entity)
  if (openDoorClasses.includes(klass)) return true
  const searchable = `${entity.entity_id} ${friendlyName(entity)}`.toLowerCase()
  if (/gateway/.test(searchable)) return false
  return /\bdoor\b|\bwindow\b|\bgarage\b|\bgate\b|\bentry\b/.test(searchable)
}

/** "Open for 12 minutes" is more actionable on a wall panel than a raw timestamp. */
function elapsed(entity: HAEntity, now: Date) {
  const changed = Date.parse(entity.last_changed)
  if (!Number.isFinite(changed)) return 'Unknown duration'
  const minutes = Math.max(0, Math.round((now.getTime() - changed) / 60_000))
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} hr ${minutes % 60} min`
  return `${Math.floor(hours / 24)} d ${hours % 24} hr`
}

function toItem(entity: HAEntity, icon: string, state: string, now: Date, inspectable = true): SecurityItem {
  return { entityId: entity.entity_id, name: friendlyName(entity), state, since: elapsed(entity, now), icon, inspectable }
}

export function SecurityPanel({ entities, onInspect, onOpenSection, onClose, now, silent = NONE }: SecurityPanelProps) {
  const ref = useDialog<HTMLElement>({ onClose })
  const all = Array.from(entities.values())
  const openDoorCountEntity = entities.get('sensor.doors_open_count')

  const openDoors = all
    .filter((entity) => entity.entity_id.startsWith('binary_sensor.') && matchesDoorSignal(entity) && entity.state === 'on')
    .map((entity) => toItem(entity, 'door-open', deviceClass(entity) === 'window' ? 'Window open' : 'Open', now))

  const countValue = Number(openDoorCountEntity?.state)
  const reportedOpenDoors = Number.isFinite(countValue) ? countValue : 0
  if (reportedOpenDoors > openDoors.length) {
    openDoors.push({
      entityId: openDoorCountEntity?.entity_id ?? 'sensor.doors_open_count',
      name: 'Additional open doors',
      state: `${reportedOpenDoors - openDoors.length} unclassified sensor${reportedOpenDoors - openDoors.length === 1 ? '' : 's'}`,
      since: 'Reported by aggregate counter',
      icon: 'door-open',
      inspectable: false,
    })
  }
  const openCovers = all
    .filter((entity) => entity.entity_id.startsWith('cover.') && ['open', 'opening'].includes(entity.state))
    .map((entity) => toItem(entity, 'warehouse', entity.state === 'opening' ? 'Opening' : 'Open', now))
  const unlockedLocks = all
    .filter((entity) => entity.entity_id.startsWith('lock.') && ['unlocked', 'open', 'jammed'].includes(entity.state))
    .map((entity) => toItem(entity, 'lock', entity.state === 'jammed' ? 'Jammed' : 'Unlocked', now))
  const leaks = all
    .filter((entity) => entity.entity_id.startsWith('binary_sensor.') && deviceClass(entity) === 'moisture' && entity.state === 'on')
    .map((entity) => toItem(entity, 'droplets', 'Moisture detected', now))
  const problems = all
    .filter((entity) => entity.entity_id.startsWith('binary_sensor.') && deviceClass(entity) === 'problem' && entity.state === 'on')
    .map((entity) => toItem(entity, 'shield', 'Reporting a problem', now))

  const notReporting = Array.from(silent.values()).map((item): SecurityItem => ({
    entityId: item.entityId, name: item.name, icon: item.kind === 'lock' ? 'lock' : 'door-open', state: 'Not reporting', since: lastHeardWords(item.lastHeard, now.getTime()), note: item.detail, inspectable: entities.has(item.entityId),
  }))

  const groups: SecurityGroup[] = ([
    { id: 'silent', title: "Not reporting: check these by hand", icon: CircleHelp, tone: 'warn', items: notReporting },
    { id: 'doors', title: 'Open doors and windows', icon: DoorOpen, tone: 'danger', items: openDoors },
    { id: 'covers', title: 'Open covers and garage', icon: Warehouse, tone: 'danger', items: openCovers },
    { id: 'locks', title: 'Unlocked locks', icon: Lock, tone: 'danger', items: unlockedLocks },
    { id: 'leaks', title: 'Leak sensors', icon: Droplets, tone: 'danger', items: leaks },
    { id: 'problems', title: 'Devices reporting problems', icon: Wrench, tone: 'warn', items: problems },
  ] satisfies SecurityGroup[]).filter((group) => group.items.length > 0)

  const total = groups.reduce((sum, group) => sum + group.items.length, 0)

  return (
    <div className="detail-backdrop" role="presentation" onClick={onClose}>
      <section ref={ref} className="detail-sheet glass-strong security-sheet" role="dialog" aria-modal="true" aria-labelledby="security-title" onClick={(event) => event.stopPropagation()}>
        <div className="sheet-handle" aria-hidden="true" />
        <header>
          <span className={`detail-icon ${total ? 'is-danger' : 'is-good'}`}><ShieldCheck size={24} aria-hidden="true" /></span>
          <div><p>Live security status</p><h2 id="security-title">{total ? `${total} item${total === 1 ? '' : 's'} need attention` : 'Everything is secure'}</h2></div>
          <button type="button" className="sheet-close" data-autofocus onClick={onClose} title="Close" aria-label="Close security details"><X size={20} aria-hidden="true" /></button>
        </header>

        {groups.length === 0 ? (
          <div className="security-clear">
            <ShieldCheck size={30} aria-hidden="true" />
            <strong>All doors closed and locked</strong>
            <p>No open doors or windows, no unlocked locks, and no leak or device faults reported right now.</p>
          </div>
        ) : (
          <div className="security-groups">
            {groups.map((group) => {
              const GroupIcon = group.icon
              return (
                <section key={group.id} className={`security-group tone-${group.tone}`}>
                  <h3><GroupIcon size={16} aria-hidden="true" />{group.title}<em>{group.items.length}</em></h3>
                  <div className="security-rows">
                    {group.items.map((item) => (
                      <button
                        type="button"
                        key={item.entityId}
                        onClick={() => {
                          if (item.inspectable === false) return
                          onInspect({ entityId: item.entityId, label: item.name, kind: 'sensor', icon: item.icon })
                        }}
                        aria-label={`Open ${item.name} details`}
                        disabled={item.inspectable === false}
                      >
                        <div><strong>{item.name}</strong><small>{item.state} · {item.since}</small>{item.note && <small className="security-note">{item.note}</small>}</div>
                        {item.inspectable === false ? <span className="security-hint">Check HA sensors</span> : <ArrowRight size={16} aria-hidden="true" />}
                      </button>
                    ))}
                  </div>
                </section>
              )
            })}
          </div>
        )}

        <button type="button" className="detail-action security-section-link" onClick={onOpenSection}>Open the Security page<ArrowRight size={16} aria-hidden="true" /></button>
      </section>
    </div>
  )
}

import { memo, useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import {
  BatteryCharging, Car, ChevronUp, CircleAlert, CircleCheck, CircleGauge, Disc3, DoorOpen, Fuel, Gauge,
  Lock, LockOpen, Moon, Plug, Route, ShieldAlert, Wrench,
} from 'lucide-react'
import { isAbortError } from './cachedFetch'
import { CarWeekPanel } from './CarWeek'
import { DepartureCard } from './DepartureCard'
import { GlassTooltip } from './chartKit'
import { chartMargin, gridProps, lineProps, seriesColor, tooltipCursor, xAxisProps, yAxisProps } from './chartTheme'
import { friendlyName } from './entityNames'
import { fetchHistory, parseHistoryStates } from './history'
import type { HistoryPoint } from './history'
import type { HAEntity, TileConfig, TileKind } from './types'
import { EmptyState, InlineError, LoadingState } from './ui/StateMessages'
import { PageFrame } from './ui/PageFrame'
import type { Tone } from './ui/PageFrame'
import { DeviceStage, type StageLight } from './ui/DeviceStage'
import { TabPager } from './ui/TabPager'
import { useVolvo } from './useVolvo'
import './VolvoView.css'

interface VolvoViewProps {
  entities: Map<string, HAEntity>
  /** Opens the shared entity detail sheet, same as tiles in every other section. */
  onExpand: (tile: TileConfig) => void
  /** Service calls, for starting the car's climate from the departure card. */
  onService?: (domain: string, service: string, data: Record<string, unknown>) => Promise<unknown>
  /** The screen shown (an index into VOLVO_TABS); the shell keeps it so rotation and the URL follow. */
  slide?: number
  onSelectSlide?: (index: number) => void
}

/** The car's two screens: today (leaving, the readings, the drawers), then trips and trends. */
const VOLVO_TABS = [
  { id: 'today', label: 'Today' },
  { id: 'trends', label: 'Trips & trends' },
] as const

/** Every entity ID below was read off the live Home Assistant dump; nothing here is guessed. */
const ID = {
  battery: 'sensor.volvo_xc60_battery',
  batteryCapacity: 'sensor.volvo_xc60_battery_capacity',
  targetCharge: 'sensor.volvo_xc60_target_battery_charge_level',
  chargingStatus: 'sensor.volvo_xc60_charging_status',
  chargingConnection: 'sensor.volvo_xc60_charging_connection_status',
  chargingPower: 'sensor.volvo_xc60_charging_power',
  chargingPowerStatus: 'sensor.volvo_xc60_charging_power_status',
  chargingType: 'sensor.volvo_xc60_charging_type',
  chargingTime: 'sensor.volvo_xc60_estimated_charging_time',
  rangeBattery: 'sensor.volvo_xc60_distance_to_empty_battery',
  rangeTank: 'sensor.volvo_xc60_distance_to_empty_tank',
  fuelAmount: 'sensor.volvo_xc60_fuel_amount',
  odometer: 'sensor.volvo_xc60_odometer',
  lock: 'lock.volvo_xc60_lock',
  connection: 'sensor.volvo_xc60_car_connection',
  engine: 'binary_sensor.volvo_xc60_engine_status',
  service: 'sensor.volvo_xc60_service',
  distanceToService: 'sensor.volvo_xc60_distance_to_service',
  timeToService: 'sensor.volvo_xc60_time_to_service',
  timeToEngineService: 'sensor.volvo_xc60_time_to_engine_service',
} as const

/** Grouped for the closures panel so a glance answers "is anything open?" without reading labels. */
const CLOSURES: { group: string; items: { entityId: string; label: string }[] }[] = [
  {
    group: 'Doors',
    items: [
      { entityId: 'binary_sensor.volvo_xc60_door_front_left', label: 'Front L' },
      { entityId: 'binary_sensor.volvo_xc60_door_front_right', label: 'Front R' },
      { entityId: 'binary_sensor.volvo_xc60_door_rear_left', label: 'Rear L' },
      { entityId: 'binary_sensor.volvo_xc60_door_rear_right', label: 'Rear R' },
    ],
  },
  {
    group: 'Windows',
    items: [
      { entityId: 'binary_sensor.volvo_xc60_window_front_left', label: 'Front L' },
      { entityId: 'binary_sensor.volvo_xc60_window_front_right', label: 'Front R' },
      { entityId: 'binary_sensor.volvo_xc60_window_rear_left', label: 'Rear L' },
      { entityId: 'binary_sensor.volvo_xc60_window_rear_right', label: 'Rear R' },
    ],
  },
  {
    group: 'Body',
    items: [
      { entityId: 'binary_sensor.volvo_xc60_hood', label: 'Hood' },
      { entityId: 'binary_sensor.volvo_xc60_tailgate', label: 'Tailgate' },
      { entityId: 'binary_sensor.volvo_xc60_tank_lid', label: 'Tank lid' },
      { entityId: 'binary_sensor.volvo_xc60_sunroof', label: 'Sunroof' },
    ],
  },
]

/**
 * The Volvo API exposes tyres as pressure *warnings*, not readings -- there is no
 * kPa/psi sensor to chart. Showing a fabricated number would be worse than showing none.
 */
const TYRES = [
  { entityId: 'binary_sensor.volvo_xc60_tire_front_left', label: 'Front left' },
  { entityId: 'binary_sensor.volvo_xc60_tire_front_right', label: 'Front right' },
  { entityId: 'binary_sensor.volvo_xc60_tire_rear_left', label: 'Rear left' },
  { entityId: 'binary_sensor.volvo_xc60_tire_rear_right', label: 'Rear right' },
]

const FLUIDS = [
  { entityId: 'binary_sensor.volvo_xc60_oil_level', label: 'Oil' },
  { entityId: 'binary_sensor.volvo_xc60_coolant_level', label: 'Coolant' },
  { entityId: 'binary_sensor.volvo_xc60_brake_fluid', label: 'Brake fluid' },
  { entityId: 'binary_sensor.volvo_xc60_washer_fluid', label: 'Washer' },
]

/** "Manual" is the odometer-style trip the driver resets; "automatic" is the current journey. */
const TRIPS = [
  {
    column: 'Current trip',
    distance: 'sensor.volvo_xc60_trip_automatic_distance',
    speed: 'sensor.volvo_xc60_trip_automatic_average_speed',
    fuel: 'sensor.volvo_xc60_trip_automatic_average_fuel_consumption',
    energy: null,
  },
  {
    column: 'Since reset',
    distance: 'sensor.volvo_xc60_trip_manual_distance',
    speed: 'sensor.volvo_xc60_trip_manual_average_speed',
    fuel: 'sensor.volvo_xc60_trip_manual_average_fuel_consumption',
    energy: 'sensor.volvo_xc60_trip_manual_average_energy_consumption',
  },
]

/** Bulb-outage sensors, matched against real entity keys rather than a hardcoded list of twenty. */
const BULB_PATTERN = /(light|beam|indication)/

/** Below this an unplugged car is worth an amber light: about one short trip left. */
const LOW_BATTERY = 20

const DEAD_STATES = new Set(['unavailable', 'unknown', 'none', ''])

/** Returns the entity only when it carries a real reading, so callers can never format `unavailable`. */
function live(entity: HAEntity | undefined) {
  return entity && !DEAD_STATES.has(entity.state) ? entity : undefined
}

function numberOf(entity: HAEntity | undefined) {
  const found = live(entity)
  if (!found) return null
  const value = Number(found.state)
  return Number.isFinite(value) ? value : null
}

function unitOf(entity: HAEntity | undefined) {
  return typeof entity?.attributes.unit_of_measurement === 'string' ? entity.attributes.unit_of_measurement : ''
}

/** `null` rather than a dash, so every caller decides its own placeholder wording. */
function measure(entity: HAEntity | undefined, digits = 0) {
  const value = numberOf(entity)
  if (value === null) return null
  const unit = unitOf(entity)
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: digits }).format(value)}${unit ? ` ${unit}` : ''}`
}

function words(state: string) {
  return state.replaceAll('_', ' ').replace(/^./, (character) => character.toUpperCase())
}

function enumLabel(entity: HAEntity | undefined) {
  const found = live(entity)
  return found ? words(found.state) : null
}

type Openness = 'open' | 'closed' | 'unknown'

function openness(entity: HAEntity | undefined): Openness {
  const found = live(entity)
  if (!found) return 'unknown'
  return found.state === 'on' ? 'open' : 'closed'
}

type Health = 'ok' | 'problem' | 'unknown'

/** Volvo's `problem` sensors read `on` for a fault, and `unknown` while the car sleeps. */
function health(entity: HAEntity | undefined): Health {
  const found = live(entity)
  if (!found) return 'unknown'
  return found.state === 'on' ? 'problem' : 'ok'
}

function relativeAge(iso: string | null | undefined) {
  if (!iso) return null
  const minutes = Math.round((Date.now() - Date.parse(iso)) / 60000)
  if (!Number.isFinite(minutes)) return null
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  return `${Math.round(hours / 24)}d ago`
}

/** Minutes are what the car reports; hours read better once a charge is more than an hour out. */
function chargeEta(minutes: number | null) {
  if (minutes === null || minutes <= 0) return null
  if (minutes < 60) return `${minutes} min`
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`
}

/** The car page re-mounts every rotation; a five-minute-old chart of a parked car is the same chart. */
const HISTORY_TTL_MS = 5 * 60_000

/** 24-hour history for one metric, from the shared history cache -- the full series, not the sparkline thumbnail. */
function useHistory(entityId: string | null) {
  const [points, setPoints] = useState<HistoryPoint[]>([])
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!entityId) return
    const abort = new AbortController()
    let stopped = false
    queueMicrotask(() => { if (!stopped) { setLoading(true); setFailed(false) } })
    fetchHistory(entityId, 24, HISTORY_TTL_MS, abort.signal)
      .then((payload) => { if (!stopped) setPoints(parseHistoryStates(payload)) })
      .catch((error: unknown) => {
        if (isAbortError(error) || stopped) return
        // The previous chart (if any) stays up; failures are not cached, so a retry refetches.
        setFailed(true)
      })
      .finally(() => { if (!stopped) setLoading(false) })
    return () => { stopped = true; abort.abort() }
  }, [entityId, attempt])

  const reload = useCallback(() => setAttempt((value) => value + 1), [])
  return { points, loading, failed, reload }
}

function formatTime(value: number) {
  return new Date(value).toLocaleTimeString([], { hour: 'numeric' })
}

function formatClock(value: string | number) {
  return new Date(Number(value)).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

const chartNumber = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 })

function clampPercent(value: number) {
  return Math.max(0, Math.min(100, value))
}

// Every prop is a primitive, so the three charts sit out the WebSocket-driven re-renders of the page around them.
const TrendChart = memo(function TrendChart({ title, entityId, unit }: { title: string; entityId: string | null; unit: string }) {
  const { points, loading, failed, reload } = useHistory(entityId)
  // Each chart carries one measure, so each takes the first series colour rather than implying
  // three related series by colouring them apart.
  const color = seriesColor(0)

  let body: ReactNode
  if (points.length > 1) {
    body = (
      <div className="volvo-chart-body" data-swipe-ignore>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={points} margin={chartMargin}>
            <CartesianGrid {...gridProps} />
            <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} tickFormatter={formatTime} minTickGap={38} {...xAxisProps} />
            <YAxis domain={['auto', 'auto']} {...yAxisProps} />
            <Tooltip
              cursor={tooltipCursor}
              content={<GlassTooltip labelFormat={formatClock} valueFormat={(value) => `${chartNumber.format(value)}${unit ? ` ${unit}` : ''}`} />}
            />
            <Area type="monotone" dataKey="value" name={title} stroke={color} fill={color} fillOpacity={0.1} connectNulls isAnimationActive={false} {...lineProps} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    )
  } else if (!entityId) {
    body = <EmptyState size="compact" icon={<Gauge />} title="No matching sensor" />
  } else if (failed) {
    body = <InlineError message="Could not load history" onRetry={reload} />
  } else if (loading) {
    body = <LoadingState size="compact" label="Loading history" />
  } else {
    body = <EmptyState size="compact" icon={<Gauge />} title="Not enough history yet" hint="Needs two readings in the last 24 hours." />
  }

  return (
    <section className="volvo-chart glass glass-card" aria-label={title}>
      <header className="volvo-card-head">
        <Gauge size={15} aria-hidden="true" />
        <h3>{title}</h3>
        {entityId && points.length > 1 && <span>{points.length} readings · 24h</span>}
      </header>
      {body}
    </section>
  )
})

function sentence(text: string) {
  return text.replace(/^./, (character) => character.toUpperCase())
}

export function VolvoView({ entities, onExpand, onService, slide, onSelectSlide }: VolvoViewProps) {
  // Kept here when the shell does not keep it (a page shown on its own).
  const [ownSlide, setOwnSlide] = useState(0)
  const selectSlide = onSelectSlide ?? setOwnSlide
  const tab = VOLVO_TABS[Math.max(0, Math.min(onSelectSlide ? slide ?? 0 : ownSlide, VOLVO_TABS.length - 1))].id
  const car = useVolvo(entities)
  // Closures, tyres and the catch-all signals live in a drawer over the page, so the page itself
  // fits one screen and never scrolls. It opens from the bar at the bottom and closes on a tap away.
  const [drawer, setDrawer] = useState<'closures' | 'tyres' | 'signals' | null>(null)
  const dock = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!drawer) return
    const away = (event: PointerEvent) => { if (!dock.current?.contains(event.target as Node)) setDrawer(null) }
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') setDrawer(null) }
    document.addEventListener('pointerdown', away)
    document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', escape) }
  }, [drawer])

  if (!car) {
    // An empty map means the socket has not delivered its first snapshot yet, not that there is no car.
    if (entities.size === 0) {
      return (
        <PageFrame className="volvo-view" icon={<Car />} title="Connecting">
          <LoadingState label="Waiting for Home Assistant" />
        </PageFrame>
      )
    }
    return (
      <PageFrame className="volvo-view" icon={<Car />} title="No car connected">
        <EmptyState
          icon={<Car />}
          title="No Volvo entities found"
          hint="Looks for sensor.*, binary_sensor.* and lock.* entities with “volvo” in their ID, from the Volvo Cars integration. This page fills in on its own once they appear."
        />
      </PageFrame>
    )
  }

  const get = (entityId: string) => entities.get(entityId)
  const open = (entityId: string, label: string, icon: string, kind: TileKind = 'sensor') => {
    if (entities.has(entityId)) onExpand({ entityId, label, kind, icon })
  }

  const battery = get(ID.battery)
  const batteryPercent = numberOf(battery)
  const targetPercent = numberOf(get(ID.targetCharge))
  const lock = get(ID.lock)
  const locked = live(lock) ? lock?.state === 'locked' : null
  const chargingStatus = get(ID.chargingStatus)
  const plugged = live(get(ID.chargingConnection))?.state === 'connected'
  const chargingNow = live(chargingStatus)?.state === 'charging'
  const chargePower = numberOf(get(ID.chargingPower))
  const eta = chargeEta(numberOf(get(ID.chargingTime)))
  const engineRunning = live(get(ID.engine))?.state === 'on'
  const connection = get(ID.connection)
  // `available` means the car is reachable now; anything else means the figures below are last-known.
  const reachable = live(connection)?.state === 'available'

  const closureItems = CLOSURES.flatMap((section) => section.items)
  const openClosures = closureItems.filter((item) => openness(get(item.entityId)) === 'open')
  const unreadClosures = closureItems.filter((item) => openness(get(item.entityId)) === 'unknown')
  const tyreFaults = TYRES.filter((tyre) => health(get(tyre.entityId)) === 'problem')
  const tyreUnread = TYRES.filter((tyre) => health(get(tyre.entityId)) === 'unknown')
  const fluidFaults = FLUIDS.filter((fluid) => health(get(fluid.entityId)) === 'problem')

  const bulbs = Array.from(entities.values()).filter((entity) => (
    entity.entity_id.startsWith('binary_sensor.volvo') && BULB_PATTERN.test(entity.entity_id)
  ))
  const bulbFaults = bulbs.filter((bulb) => health(bulb) === 'problem')

  const serviceState = live(get(ID.service))
  const serviceWarning = Boolean(serviceState && serviceState.state !== 'no_warning')

  const alerts = openClosures.length + tyreFaults.length + fluidFaults.length + bulbFaults.length
    + (locked === false ? 1 : 0) + (serviceWarning ? 1 : 0)

  const heroCards: {
    entityId: string
    label: string
    icon: string
    tone?: Tone
    kind?: TileKind
    glyph: ReactNode
    value: string
    detail: string
    /** A recessed fill for figures that are a share of something, so the proportion reads at a glance. */
    meter?: { percent: number; label: string; target?: number | null }
  }[] = [
    {
      entityId: ID.rangeTank,
      label: 'Fuel',
      icon: 'droplets',
      glyph: <Fuel size={15} />,
      value: measure(get(ID.fuelAmount), 1) ?? '--',
      detail: measure(get(ID.rangeTank), 0) ? `${measure(get(ID.rangeTank), 0)} range` : 'No reading',
    },
    {
      entityId: ID.odometer,
      label: 'Odometer',
      icon: 'gauge',
      glyph: <CircleGauge size={15} />,
      value: measure(get(ID.odometer), 0) ?? '--',
      detail: measure(get(ID.distanceToService), 0) ? `${measure(get(ID.distanceToService), 0)} to service` : 'Service distance unknown',
    },
    {
      entityId: ID.lock,
      label: 'Locks',
      icon: 'lock',
      tone: locked === false ? 'danger' : undefined,
      kind: 'lock',
      glyph: locked === false ? <LockOpen size={15} /> : <Lock size={15} />,
      value: locked === null ? '--' : locked ? 'Locked' : 'Unlocked',
      detail: engineRunning ? 'Engine running' : openClosures.length > 0
        ? `${openClosures.length} open`
        : unreadClosures.length === closureItems.length ? 'Closures not reported' : 'All closed',
    },
  ]

  // The light behind the car: green only while it charges, so a dark car is simply parked.
  const chargeState = live(chargingStatus)?.state
  const chargeFault = chargeState === 'error' || live(get(ID.chargingConnection))?.state === 'fault'
  const exposed = locked === false || openClosures.length > 0
  const low = batteryPercent !== null && batteryPercent < LOW_BATTERY && !plugged
  const light: StageLight = chargeFault ? 'danger' : chargingNow ? 'good' : exposed ? 'danger' : low ? 'warn' : 'off'
  const chargeTitle = chargeFault ? 'Charging problem' : chargingNow ? 'Charging'
    : chargeState === 'done' ? 'Charged' : chargeState === 'scheduled' ? 'Charging later'
      : plugged ? 'Plugged in, not charging' : live(get(ID.chargingConnection)) ? 'Not plugged in' : 'No reading from the car'
  const chargeDetail = [
    chargingNow && eta ? `${eta} left` : null,
    chargingNow && chargePower !== null && chargePower > 0 ? measure(get(ID.chargingPower), 0) : null,
    targetPercent !== null && targetPercent < 100 ? `to ${Math.round(targetPercent)}%` : null,
  ].filter(Boolean).join(' · ')

  // The catch-all grid keeps this page zero-config: a sensor the integration adds
  // tomorrow still surfaces, without duplicating anything shown explicitly above.
  const shownIds = new Set<string>([
    ...Object.values(ID),
    ...TRIPS.flatMap((trip) => [trip.distance, trip.speed, trip.fuel, trip.energy].filter((value): value is string => Boolean(value))),
  ])
  const otherMetrics = car.metrics.filter((metric) => !shownIds.has(metric.entityId))

  const lastUpdated = car.updatedAt ? new Date(car.updatedAt).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '--'

  // The sub-heading answers the two questions asked of a parked car: is it locked, and how full is it.
  const securityWord = engineRunning ? 'Engine running' : locked === null ? null : locked ? 'Locked' : 'Unlocked'
  const chargeWord = batteryPercent === null ? null : chargingNow
    ? `Charging · ${Math.round(batteryPercent)}%`
    : `${Math.round(batteryPercent)}% charged`
  const title = [securityWord, chargeWord].filter(Boolean).join(' · ') || car.deviceName
  const pageTone: Tone = alerts > 0 ? 'warn' : locked ? 'good' : 'neutral'

  const attention = [
    locked === false ? 'unlocked' : null,
    openClosures.length > 0 ? `${openClosures.length} open` : null,
    tyreFaults.length > 0 ? `${tyreFaults.length} tyre warning${tyreFaults.length === 1 ? '' : 's'}` : null,
    fluidFaults.length > 0 ? `${fluidFaults.length} fluid low` : null,
    bulbFaults.length > 0 ? `${bulbFaults.length} bulb out` : null,
    serviceWarning ? 'service due' : null,
  ].filter(Boolean).join(' · ')

  const closuresAlert = openClosures.length > 0 || locked === false
  const tyresAlert = tyreFaults.length > 0
  const dockButtons: { id: 'closures' | 'tyres' | 'signals'; label: string; status: string; alert: boolean; icon: ReactNode }[] = [
    {
      id: 'closures', label: 'Closures', alert: closuresAlert, icon: closuresAlert ? <CircleAlert size={16} /> : <DoorOpen size={16} />,
      status: closuresAlert
        ? [locked === false ? 'Unlocked' : null, openClosures.length > 0 ? `${openClosures.length} open` : null].filter(Boolean).join(' · ')
        : unreadClosures.length === closureItems.length ? 'Not reported' : 'All closed',
    },
    {
      id: 'tyres', label: 'Tyres', alert: tyresAlert, icon: tyresAlert ? <CircleAlert size={16} /> : <Disc3 size={16} />,
      status: tyresAlert ? `${tyreFaults.length} low` : tyreUnread.length === TYRES.length ? 'Not reported' : 'All nominal',
    },
    ...(otherMetrics.length > 0 ? [{ id: 'signals' as const, label: 'More signals', alert: false, icon: <Gauge size={16} />, status: `${otherMetrics.length} sensors` }] : []),
  ]

  const closuresBody = (
    <div className="volvo-drawer-closures">

      {CLOSURES.map((group) => (
        <div key={group.group} className="volvo-closure-group">
          <h4>{group.group}</h4>
          <div className="volvo-closure-cells">
            {group.items.map((item) => {
              const state = openness(get(item.entityId))
              return (
                <button
                  key={item.entityId}
                  type="button"
                  className={`volvo-cell is-${state}`}
                  onClick={() => open(item.entityId, `${group.group} ${item.label}`, 'door-open')}
                  disabled={!entities.has(item.entityId)}
                  title={`${item.label}: ${state === 'unknown' ? 'not reported' : state}`}
                >
                  <em>{item.label}</em>
                  <b>{state === 'open' ? 'Open' : state === 'closed' ? 'Closed' : '—'}</b>
                </button>
              )
            })}
          </div>
        </div>
      ))}
      <div className="volvo-closure-group">
        <h4>Central lock</h4>
        <div className="volvo-closure-cells">
          <button
            type="button"
            className={`volvo-cell is-wide ${locked === false ? 'is-open' : locked ? 'is-closed' : 'is-unknown'}`}
            onClick={() => open(ID.lock, 'Central lock', 'lock', 'lock')}
            disabled={!entities.has(ID.lock)}
          >
            <em>Doors</em>
            <b>{locked === null ? '—' : locked ? 'Locked' : 'Unlocked'}</b>
          </button>
        </div>
      </div>
    </div>
  )
  const tyresBody = (
    <>

      {/* Laid out as the car sits on the road, so "rear left" needs no reading. */}
      <div className="volvo-tyre-plan">
        {TYRES.map((tyre) => {
          const state = health(get(tyre.entityId))
          return (
            <button
              key={tyre.entityId}
              type="button"
              className={`volvo-tyre is-${state}`}
              onClick={() => open(tyre.entityId, `Tyre ${tyre.label}`, 'gauge')}
              disabled={!entities.has(tyre.entityId)}
              title={`${tyre.label}: ${state === 'problem' ? 'low pressure' : state === 'ok' ? 'nominal' : 'not reported'}`}
            >
              <em>{tyre.label}</em>
              <b>{state === 'problem' ? 'Low' : state === 'ok' ? 'OK' : '—'}</b>
            </button>
          )
        })}
      </div>
      <p className="volvo-note">
        The car reports pressure <strong>warnings</strong>, not psi values, so there is no pressure reading to show.
      </p>
    </>
  )
  const signalsBody = (

    <div className="volvo-metric-grid">
      {otherMetrics.map((metric) => (
        <button
          key={metric.entityId}
          type="button"
          className="volvo-metric-card"
          onClick={() => open(metric.entityId, metric.label, 'gauge')}
        >
          <span>{metric.label}</span>
          <strong>{metric.value}</strong>
        </button>
      ))}
    </div>
  )

  return (
    <PageFrame
      className="volvo-view"
      icon={<Car />}
      eyebrow={car.deviceName}
      title={title}
      tone={pageTone}
      meta={`Updated ${lastUpdated}${relativeAge(car.updatedAt) ? ` · ${relativeAge(car.updatedAt)}` : ''} · ${car.metrics.length + car.binaries.length} signals`}
    >
      {tab === 'today' && <>
      {/* Naming the connection state stops a sleeping car's last-known figures reading as live. */}
      {connection && !reachable && (
        <p className="volvo-banner is-asleep" role="status">
          <Moon size={15} aria-hidden="true" />
          <span>Car reports “{enumLabel(connection) ?? 'no connection'}”. Figures below are the last values it sent.</span>
        </p>
      )}
      {alerts > 0 && (
        <p className="volvo-banner is-attention" role="status">
          <ShieldAlert size={15} aria-hidden="true" />
          <span>{sentence(attention)}</span>
        </p>
      )}

      <DeviceStage slot="car" alt={car.deviceName} light={light} active={chargingNow} asleep={!reachable} placeholder={<Car />}>
        <button type="button" className="volvo-stage-charge" onClick={() => open(ID.chargingStatus, 'Charging', 'battery')} disabled={!entities.has(ID.chargingStatus)}>
          <span className={`volvo-stage-state is-${chargeFault ? 'danger' : chargingNow ? 'good' : low ? 'warn' : 'plain'}`}>
            {chargingNow ? <BatteryCharging size={20} aria-hidden="true" /> : <Plug size={20} aria-hidden="true" />}{chargeTitle}
          </span>
          {chargeDetail && <small>{chargeDetail}</small>}
        </button>
        {exposed && (
          <button type="button" className="volvo-stage-open" onClick={() => setDrawer('closures')}>
            <LockOpen size={17} aria-hidden="true" />{[locked === false ? 'Unlocked' : null, openClosures.length ? `${openClosures.length} open` : null].filter(Boolean).join(' · ')}
          </button>
        )}
        <button type="button" className="volvo-stage-level" onClick={() => open(ID.battery, 'Battery', 'battery')} disabled={!entities.has(ID.battery)}>
          <strong className="reading">{batteryPercent === null ? '--' : Math.round(batteryPercent)}<small>%</small></strong>
          <span className="volvo-meter glass-inset" role="meter" aria-label="Battery charge" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(batteryPercent ?? 0)}>
            <i className={chargingNow ? 'is-charging' : undefined} style={{ width: `${clampPercent(batteryPercent ?? 0)}%` }} />
            {targetPercent !== null && targetPercent > 0 && targetPercent < 100 && <b style={{ left: `${targetPercent}%` }} aria-hidden="true" />}
          </span>
          <small>{measure(get(ID.rangeBattery), 0) ? `${measure(get(ID.rangeBattery), 0)} on battery` : 'Range unknown'}{measure(get(ID.rangeTank), 0) ? ` · ${measure(get(ID.rangeTank), 0)} on fuel` : ''}</small>
        </button>
      </DeviceStage>

      {onService && <DepartureCard onService={onService} />}

      <div className="volvo-hero-row">
        {heroCards.map((card) => {
          const known = entities.has(card.entityId)
          return (
            <button
              key={card.entityId}
              type="button"
              className={`volvo-hero-card glass glass-card${card.tone ? ` tone-${card.tone}` : ''}`}
              onClick={known ? () => open(card.entityId, card.label, card.icon, card.kind) : undefined}
              disabled={!known}
              title={known ? `Open ${card.label} history` : `${card.label} is unavailable`}
            >
              <span className="volvo-hero-label">{card.glyph} {card.label}</span>
              <strong>{card.value}</strong>
              {card.meter && (
                <span
                  className="volvo-meter glass-inset"
                  role="meter"
                  aria-label={card.meter.label}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.round(card.meter.percent)}
                >
                  <i style={{ width: `${card.meter.percent}%` }} />
                  {card.meter.target != null && card.meter.target > 0 && card.meter.target < 100 && (
                    <b style={{ left: `${card.meter.target}%` }} aria-hidden="true" />
                  )}
                </span>
              )}
              <small>{card.detail}</small>
            </button>
          )
        })}
      </div>

      </>}

      {tab === 'trends' && <>
      <div className="volvo-mid">
        <CarWeekPanel compact />
        <section className="volvo-panel glass glass-card" aria-label="Trip and efficiency">
          <header className="volvo-card-head">
            <Route size={15} aria-hidden="true" />
            <h3>Trip &amp; efficiency</h3>
            <span>{measure(get(ID.odometer), 0) ? `${measure(get(ID.odometer), 0)} total` : 'Odometer unknown'}</span>
          </header>
          <div className="volvo-trip-grid">
            {TRIPS.map((trip) => (
              <div key={trip.column} className="volvo-trip-column">
                <h4>{trip.column}</h4>
                {[
                  { entityId: trip.distance, label: 'Distance', digits: 1 },
                  { entityId: trip.speed, label: 'Avg speed', digits: 1 },
                  { entityId: trip.fuel, label: 'Fuel use', digits: 2 },
                  { entityId: trip.energy, label: 'Energy use', digits: 1 },
                ].map((row) => {
                  if (!row.entityId) return null
                  const entity = get(row.entityId)
                  const value = measure(entity, row.digits)
                  return (
                    <button
                      key={row.entityId}
                      type="button"
                      className="volvo-stat"
                      onClick={() => open(row.entityId as string, `${trip.column} ${row.label}`, 'gauge')}
                      disabled={!entities.has(row.entityId)}
                    >
                      <em>{row.label}</em>
                      <b className={value ? undefined : 'is-blank'}>{value ?? 'No reading'}</b>
                    </button>
                  )
                })}
              </div>
            ))}
          </div>
        </section>

        <section className="volvo-panel glass glass-card" aria-label="Service and health">
          <header className="volvo-card-head">
            <Wrench size={15} aria-hidden="true" />
            <h3>Service &amp; health</h3>
            <span className={serviceWarning ? 'is-attention' : undefined}>{enumLabel(get(ID.service)) ?? 'Not reported'}</span>
          </header>
          <div className="volvo-stat-grid">
            {[
              { entityId: ID.distanceToService, label: 'To service', digits: 0 },
              { entityId: ID.timeToService, label: 'Service in', digits: 0 },
              { entityId: ID.timeToEngineService, label: 'Engine service', digits: 0 },
            ].map((row) => {
              const value = measure(get(row.entityId), row.digits)
              return (
                <button
                  key={row.entityId}
                  type="button"
                  className="volvo-stat"
                  onClick={() => open(row.entityId, row.label, 'gauge')}
                  disabled={!entities.has(row.entityId)}
                >
                  <em>{row.label}</em>
                  <b className={value ? undefined : 'is-blank'}>{value ?? 'No reading'}</b>
                </button>
              )
            })}
          </div>

          {/* Only failures earn their own chip; everything fine collapses to one reassuring word. */}
          <div className="volvo-chips is-compact">
            {fluidFaults.length === 0 ? (
              <span className={`volvo-chip glass-pill ${FLUIDS.some((fluid) => health(get(fluid.entityId)) === 'ok') ? 'is-ok' : 'is-unknown'}`}>
                <CircleCheck size={13} aria-hidden="true" />Fluids {FLUIDS.some((fluid) => health(get(fluid.entityId)) === 'ok') ? 'OK' : '—'}
              </span>
            ) : fluidFaults.map((fluid) => (
              <button key={fluid.entityId} type="button" className="volvo-chip glass-pill is-problem" onClick={() => open(fluid.entityId, `${fluid.label} level`, 'droplets')}>
                <CircleAlert size={13} aria-hidden="true" />{fluid.label}<i>low</i>
              </button>
            ))}
            {bulbs.length > 0 && (bulbFaults.length === 0 ? (
              <span className="volvo-chip glass-pill is-ok"><CircleCheck size={13} aria-hidden="true" />{bulbs.length} bulbs OK</span>
            ) : bulbFaults.map((bulb) => (
              <button key={bulb.entity_id} type="button" className="volvo-chip glass-pill is-problem" onClick={() => open(bulb.entity_id, friendlyName(bulb, bulb.entity_id), 'lightbulb')}>
                <CircleAlert size={13} aria-hidden="true" />{friendlyName(bulb, bulb.entity_id).replace(/^Volvo\s*XC60\s*/i, '')}<i>out</i>
              </button>
            )))}
            <button
              type="button"
              className={`volvo-chip glass-pill ${engineRunning ? 'is-problem' : 'is-ok'}`}
              onClick={() => open(ID.engine, 'Engine status', 'car')}
              disabled={!entities.has(ID.engine)}
            >
              {engineRunning ? 'Engine running' : live(get(ID.engine)) ? 'Engine off' : 'Engine —'}
            </button>
            <button
              type="button"
              className={`volvo-chip glass-pill ${reachable ? 'is-ok' : 'is-unknown'}`}
              onClick={() => open(ID.connection, 'Car connection', 'wifi')}
              disabled={!entities.has(ID.connection)}
            >
              {enumLabel(connection) ?? 'Connection —'}
            </button>
            <button
              type="button"
              className={`volvo-chip glass-pill ${plugged ? 'is-ok' : 'is-unknown'}`}
              onClick={() => open(ID.chargingPowerStatus, 'Charging power status', 'battery')}
              disabled={!entities.has(ID.chargingPowerStatus)}
            >
              {enumLabel(get(ID.chargingPowerStatus)) ?? 'Charge point —'}
            </button>
          </div>
        </section>
      </div>

      <div className="volvo-chart-row">
        <TrendChart title="Battery" entityId={entities.has(ID.battery) ? ID.battery : null} unit={unitOf(battery)} />
        <TrendChart title="Electric range" entityId={entities.has(ID.rangeBattery) ? ID.rangeBattery : null} unit={unitOf(get(ID.rangeBattery))} />
        <TrendChart title="Charging power" entityId={entities.has(ID.chargingPower) ? ID.chargingPower : null} unit={unitOf(get(ID.chargingPower))} />
      </div>
      </>}

      {/* Minimised by default: a button per group, amber with the problem written on it when
          something needs attention, and a drawer that opens over the page when touched. */}
      {tab === 'today' && <div className="volvo-dock" ref={dock}>
        {drawer && (
          <div className="volvo-drawer glass-strong" id="volvo-drawer" role="region" aria-label={dockButtons.find((button) => button.id === drawer)?.label}>
            {drawer === 'closures' && closuresBody}
            {drawer === 'tyres' && tyresBody}
            {drawer === 'signals' && signalsBody}
          </div>
        )}
        <div className="volvo-strip">
          {dockButtons.map((button) => {
            const active = drawer === button.id
            return (
              <button
                key={button.id}
                type="button"
                className={`volvo-dock-btn glass-pill${button.alert ? ' has-alert' : ''}${active ? ' is-open' : ''}`}
                aria-expanded={active}
                aria-controls="volvo-drawer"
                onClick={() => setDrawer(active ? null : button.id)}
              >
                {button.icon}
                <span>{button.label}</span>
                <strong>{button.status}</strong>
                <ChevronUp size={14} className="volvo-dock-chevron" aria-hidden="true" />
              </button>
            )
          })}
        </div>
      </div>}
      <TabPager
        label="Car screens"
        idPrefix="volvo"
        active={tab}
        onChange={(id) => selectSlide(VOLVO_TABS.findIndex((item) => item.id === id))}
        tabs={[...VOLVO_TABS]}
      />
    </PageFrame>
  )
}

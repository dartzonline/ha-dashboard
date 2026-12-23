import type { ReactNode } from 'react'
import { ChevronRight, CloudMoon, CloudSun, Shield, ShieldAlert, Users, Zap } from 'lucide-react'
import { findWholeHomeMeter } from './energyMeter'
import { friendlyName } from './entityNames'
import { sectionIcons } from './icons'
import type { SilentDevice } from './useHouseChecks'
import type { DashboardSection, HAEntity } from './types'
import './HomeLauncher.css'

/** The rooms and systems shown as spaces on Home, in this order, when the household has them. */
const SPACE_IDS = ['lights', 'climate', 'security', 'hatch', 'appliances', 'scenes']

const NOTHING_SILENT: ReadonlyMap<string, SilentDevice> = new Map()

interface HomeLauncherProps {
  entities: Map<string, HAEntity>
  sections: DashboardSection[]
  now: Date
  /** The current home mode, when the backend offers modes. */
  mode?: { label: string; hint: string; icon: ReactNode }
  onOpenMode: () => void
  onSelect: (sectionId: string) => void
  onInspectSecurity: () => void
  onOpenClock: () => void
  energyMeterId: string | null
  energyRatePerKwh: number | null
  seasonLabel?: string | null
  /** The latest line from the house review; left out in Guest mode. */
  review?: ReactNode
  /** A machine that is running, said on the Appliances button instead of a count. */
  laundry?: string | null
  /** Devices that stopped reporting, whose shown state is not to be trusted. */
  silent?: ReadonlyMap<string, SilentDevice>
  /** What needs attention, beside the review. */
  notices?: ReactNode
}

function greeting(hour: number) {
  if (hour >= 5 && hour < 12) return 'Good morning'
  if (hour >= 12 && hour < 17) return 'Good afternoon'
  if (hour >= 17 && hour < 22) return 'Good evening'
  return 'Good night'
}

function numeric(entity: HAEntity | undefined) {
  const value = Number(entity?.state)
  return entity && entity.state.trim() !== '' && Number.isFinite(value) ? value : null
}

const deviceClass = (entity: HAEntity) => String(entity.attributes.device_class ?? '')
const isOn = (entity: HAEntity | undefined) => Boolean(entity && ['on', 'open', 'unlocked', 'playing', 'heat', 'cool', 'heat_cool'].includes(entity.state))

/** Home's lead: a greeting and the time, the house's mode, four glances, and its spaces. */
export function HomeLauncher({ entities, sections, now, mode, onOpenMode, onSelect, onInspectSecurity, onOpenClock, energyMeterId, energyRatePerKwh, seasonLabel, review, notices, laundry, silent = NOTHING_SILENT }: HomeLauncherProps) {
  const all = Array.from(entities.values())
  const time = now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
  const [clock, meridiem] = time.split(/\s(?=[AP]M$)/i)

  // Weather
  const weather = entities.get('weather.forecast_home') ?? all.find((entity) => entity.entity_id.startsWith('weather.'))
  const outside = numeric(entities.get('sensor.open_weather_temperature')) ?? numeric(weather ? { ...weather, state: String(weather.attributes.temperature ?? '') } : undefined)
  const unit = String(entities.get('sensor.open_weather_temperature')?.attributes.unit_of_measurement ?? weather?.attributes.temperature_unit ?? '°')
  const condition = String(weather?.state ?? '').replace('partlycloudy', 'partly cloudy').replace('clear-night', 'clear').replaceAll('-', ' ')
  const humidity = numeric(entities.get('sensor.open_weather_humidity'))
  const wind = numeric(entities.get('sensor.open_weather_windspeed'))
  const night = weather?.state === 'clear-night' || entities.get('sun.sun')?.state === 'below_horizon'

  // Security
  const locks = all.filter((entity) => entity.entity_id.startsWith('lock.') && entity.state !== 'unavailable')
  const unlocked = locks.filter((entity) => ['unlocked', 'open', 'jammed'].includes(entity.state))
  const doors = all.filter((entity) => entity.entity_id.startsWith('binary_sensor.') && ['door', 'garage_door', 'window', 'opening'].includes(deviceClass(entity)))
  const reportedDoors = numeric(entities.get('sensor.doors_open_count')) ?? 0
  const openDoors = Math.max(reportedDoors, doors.filter((entity) => entity.state === 'on').length)
  const leaks = all.filter((entity) => entity.entity_id.startsWith('binary_sensor.') && deviceClass(entity) === 'moisture' && entity.state === 'on')
  const issues = unlocked.length + openDoors + leaks.length
  // A lock that stopped reporting still reads "locked": say so instead of calling the house locked.
  const unsure = Array.from(silent.values()).filter((item) => ['lock', 'garage', 'door'].includes(item.kind))
  const securityTitle = issues === 0 && unsure.length ? `Check ${unsure.length} door${unsure.length === 1 ? '' : 's'}` : issues === 0 ? (locks.length ? 'All locked' : 'Secure') : unlocked.length ? `${unlocked.length} unlocked` : openDoors ? `${openDoors} door${openDoors === 1 ? '' : 's'} open` : 'Leak detected'
  const securityDetail = unsure.length && !unlocked.length && !leaks.length
    ? `${unsure.map((item) => item.name).slice(0, 2).join(', ')} not reporting`
    : issues === 0
    ? `${locks.length} lock${locks.length === 1 ? '' : 's'} · no leaks`
    : unlocked.length ? unlocked.map((entity) => friendlyName(entity)).slice(0, 2).join(', ') : leaks.length ? friendlyName(leaks[0]) : 'Tap to see which'

  // Energy: the whole-home meter's running monthly total, priced at the household's rate.
  const meterId = findWholeHomeMeter(entities, energyMeterId)
  const meter = meterId ? entities.get(meterId) : undefined
  const kwh = numeric(meter)
  const cost = kwh !== null && energyRatePerKwh ? kwh * energyRatePerKwh : null

  // Who's home
  const people = all.filter((entity) => entity.entity_id.startsWith('person.'))
  const peopleHome = people.filter((entity) => entity.state === 'home')
  const phonesHome = all.filter((entity) => entity.entity_id.startsWith('device_tracker.') && entity.state === 'home').length
  const presenceTitle = people.length
    ? peopleHome.length === 0 ? 'Nobody home' : peopleHome.length === people.length ? 'Everyone home' : `${peopleHome.length} of ${people.length} home`
    : `${phonesHome} devices`
  const presenceDetail = people.length
    ? people.map((entity) => `${friendlyName(entity).split(/\s+/)[0]} ${entity.state === 'home' ? 'home' : 'away'}`).join(' · ')
    : 'on the network'

  const spaces = SPACE_IDS
    .map((id) => sections.find((section) => section.id === id))
    .filter((section): section is DashboardSection => Boolean(section))
    .map((section) => describeSpace(section, entities, silent))
    .map((space) => space.section.id === 'appliances' && laundry ? { ...space, summary: laundry } : space)

  return (
    <section className="home-launcher" aria-label="Home at a glance">
      <div className="home-hero">
        <p className="eyebrow">{now.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}{seasonLabel ? ` · ${seasonLabel}` : ''}</p>
        <p className="home-greeting">{greeting(now.getHours())}</p>
        <button type="button" className="home-time" onClick={onOpenClock} aria-label={`${time}, open World time`}>
          <span className="reading">{clock}</span>{meridiem && <small>{meridiem}</small>}
        </button>
        {mode && (
          <button type="button" className="home-mode" onClick={onOpenMode} aria-label={`Change home mode, now ${mode.label}`}>
            <span className="home-mode-icon" aria-hidden="true">{mode.icon}</span>
            <span><strong>{mode.label}</strong><small>{mode.hint}</small></span>
            <ChevronRight size={18} aria-hidden="true" />
          </button>
        )}
      </div>

      <div className="home-glances">
        <button type="button" className="glance-card" onClick={() => onSelect('weather')}>
          <span className="glance-label">{night ? <CloudMoon size={18} aria-hidden="true" /> : <CloudSun size={18} aria-hidden="true" />}Outside</span>
          <strong className="glance-value reading" aria-label={outside !== null ? `${Math.round(outside)} ${unit}` : 'No reading'}>{outside !== null ? `${Math.round(outside)}°` : '--'}</strong>
          <span className="glance-detail">{[condition && condition.charAt(0).toUpperCase() + condition.slice(1), humidity !== null ? `${Math.round(humidity)}% humidity` : '', wind !== null ? `${Math.round(wind)} mph` : ''].filter(Boolean).join(' · ') || 'Waiting for weather'}</span>
        </button>
        <button type="button" className={`glance-card${issues ? ' is-alert' : unsure.length ? ' is-unsure' : ''}`} onClick={onInspectSecurity}>
          <span className="glance-label">{issues || unsure.length ? <ShieldAlert size={18} aria-hidden="true" /> : <Shield size={18} aria-hidden="true" />}Security</span>
          <strong className="glance-value glance-word">{securityTitle}</strong>
          <span className="glance-detail">{securityDetail}</span>
        </button>
        <button type="button" className="glance-card" onClick={() => onSelect('energy')}>
          <span className="glance-label"><Zap size={18} aria-hidden="true" />Energy this month</span>
          <strong className="glance-value reading">{kwh !== null ? Math.round(kwh).toLocaleString() : '--'}<small>kWh</small></strong>
          <span className="glance-detail">{cost !== null ? `About $${Math.round(cost).toLocaleString()} so far` : meter ? friendlyName(meter) : 'No whole-home meter yet'}</span>
        </button>
        <div className="glance-card" role="group" aria-label="Who's home">
          <span className="glance-label"><Users size={18} aria-hidden="true" />Who&apos;s home</span>
          <strong className="glance-value glance-word">{presenceTitle}</strong>
          <span className="glance-detail">{presenceDetail}</span>
        </div>
      </div>

      {spaces.length > 0 && (
        <nav className="home-spaces" aria-label="Spaces" data-swipe-ignore>
          {spaces.map(({ section, summary, lit }) => {
            const Icon = sectionIcons[section.id] ?? Shield
            return (
              <button type="button" key={section.id} className={`space-card${lit ? ' is-lit' : ''}`} data-space={section.id} onClick={() => onSelect(section.id)}>
                <span className="space-icon" aria-hidden="true"><Icon size={22} /></span>
                <span className="space-name">{section.label}</span>
                <span className="space-summary">{summary}</span>
              </button>
            )
          })}
        </nav>
      )}
      {(review || notices) && <div className="home-foot">{review}{notices}</div>}
    </section>
  )
}

/** One line on what a space is doing now, and whether it is "lit" (warmed on the card). */
function describeSpace(section: DashboardSection, entities: Map<string, HAEntity>, silent: ReadonlyMap<string, SilentDevice>) {
  const tiles = section.tiles.map((tile) => entities.get(tile.entityId)).filter((entity): entity is HAEntity => Boolean(entity))
  if (section.id === 'lights') {
    const on = tiles.filter((entity) => entity.state === 'on').length
    return { section, summary: on ? `${on} of ${tiles.length} on` : 'All off', lit: on > 0 }
  }
  if (section.id === 'climate') {
    const thermostat = tiles.find((entity) => entity.entity_id.startsWith('climate.'))
    const current = Number(thermostat?.attributes.current_temperature)
    const target = Number(thermostat?.attributes.temperature)
    if (thermostat && Number.isFinite(current)) {
      const action = String(thermostat.attributes.hvac_action ?? thermostat.state)
      return { section, summary: `${Math.round(current)}° inside${Number.isFinite(target) ? ` · set ${Math.round(target)}°` : ''}`, lit: action === 'heating' }
    }
  }
  if (section.id === 'security') {
    const open = tiles.filter((entity) => ['unlocked', 'open', 'on', 'opening'].includes(entity.state)).length
    const unsure = section.tiles.filter((tile) => silent.has(tile.entityId)).length
    return { section, summary: open ? `${open} need a look` : unsure ? `${unsure} not reporting` : 'All closed', lit: false }
  }
  if (section.id === 'hatch') {
    const light = Array.from(entities.values()).find((entity) => /^light\.\w*hatch\w*_night_light$/.test(entity.entity_id))
    return { section, summary: light ? (light.state === 'on' ? 'Night light on' : 'Night light off') : 'Nursery', lit: light?.state === 'on' }
  }
  const active = tiles.filter(isOn).length
  return { section, summary: tiles.length ? (active ? `${active} running` : `${tiles.length} quiet`) : 'Open', lit: false }
}

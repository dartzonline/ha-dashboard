import { dashboardSections } from './dashboardConfig'
import { friendlyName } from './entityNames'
import type { StageStory } from './houseStage'
import type { HAEntity } from './types'
import type { HouseWindow } from './ui/DeviceArt'

type Entities = Map<string, HAEntity>
const LABELS = new Map(dashboardSections.flatMap((section) => section.tiles.map((tile) => [tile.entityId, tile.label] as const)))
const named = (entity: HAEntity) => LABELS.get(entity.entity_id) ?? friendlyName(entity)
const list = (names: string[]) => names.length > 3 ? `${names.slice(0, 2).join(', ')} and ${names.length - 2} more` : names.join(', ')
const value = (entity: HAEntity | undefined) => {
  const number = Number(entity?.state)
  return entity && entity.state !== '' && Number.isFinite(number) ? number : null
}

/** Which window at the front each room's light shows in. */
const WINDOW_WORDS: [RegExp, HouseWindow][] = [
  [/chandelier|entry|foyer/i, 'entry'], [/nursery|master|primary|bedroom|guest/i, 'upstairs'], [/media|office|game/i, 'wing'], [/main|living|dining|kitchen|pantry/i, 'downstairs'],
]

/** Which parts of the house are lit, from the lights that have a tile on the Lights page. */
export function lightsStory(entities: Entities, ids: string[]): StageStory & { lit: HouseWindow[]; porch: boolean; driveway: boolean; garageLight: boolean; yard: boolean } {
  const names = ids.map((id) => entities.get(id)).filter((entity): entity is HAEntity => entity?.state === 'on').map(named)
  const has = (word: RegExp) => names.some((name) => word.test(name))
  const lamps = names.filter((name) => !/clock/i.test(name))
  return {
    lit: WINDOW_WORDS.filter(([word]) => lamps.some((name) => word.test(name))).map(([, window]) => window),
    porch: has(/porch/i), driveway: has(/drive/i), garageLight: has(/garr?age/i), yard: has(/landscape|garden/i),
    light: names.length ? 'lamp' : 'off', title: names.length ? `${names.length} on` : 'All off', detail: names.length ? list(names) : 'No light is on',
  }
}

export interface RoomWarmth { label: string; current: number | null; frozenSince: string | null }
/** The windows are warm or cool when the rooms, taken together, are a degree or more off the thermostat. */
export function comfortStory(report: RoomWarmth[], reference: number | null): StageStory & { windows: 'warm' | 'cool' | 'dark' } {
  const known = report.filter((room) => room.current !== null && !room.frozenSince).sort((a, b) => b.current! - a.current!)
  if (!known.length) return { windows: 'dark', light: 'off', title: 'No readings', detail: 'No room sensor is reporting' }
  const [warm, cool] = [known[0], known[known.length - 1]]
  const gap = reference === null ? 0 : known.reduce((sum, room) => sum + room.current!, 0) / known.length - reference
  const windows = gap >= 1 ? 'warm' as const : gap <= -1 ? 'cool' as const : 'dark' as const
  return { windows, light: windows === 'warm' ? 'heat' : windows === 'cool' ? 'cool' : 'off', title: `${Math.round(warm.current! - cool.current!)}° apart`, detail: `Warmest: ${warm.label} ${Math.round(warm.current!)}° · coolest: ${cool.label} ${Math.round(cool.current!)}°` }
}

/** The lowest battery of anything fixed to the house; phones and the car charge themselves. */
export function batteryStory(entities: Entities): StageStory & { percent: number | null } {
  const levels = Array.from(entities.values())
    .filter((entity) => entity.entity_id.startsWith('sensor.') && entity.attributes.device_class === 'battery' && !/phone|ipad|watch|volvo|vacuum|roborock/i.test(`${entity.entity_id} ${friendlyName(entity)}`))
    .flatMap((entity) => { const level = value(entity); return level === null ? [] : [{ level, name: friendlyName(entity).replace(/\s*battery( level)?$/i, '') }] })
    .sort((a, b) => a.level - b.level)
  if (!levels.length) return { percent: null, light: 'off', title: 'No batteries found', detail: 'Nothing reports a battery level' }
  const low = levels.filter((item) => item.level <= 20)
  return { percent: levels[0].level, light: levels[0].level <= 15 ? 'danger' : low.length ? 'warn' : 'good', title: `Lowest battery ${Math.round(levels[0].level)}%`, detail: low.length > 1 ? `${levels[0].name} · ${low.length} below 20%` : levels[0].name }
}

export function purifierStory(entities: Entities): StageStory & { running: boolean; filter: number | null } {
  const all = Array.from(entities.values())
  const fan = all.find((entity) => entity.entity_id.startsWith('fan.'))
  const filter = value(all.find((entity) => /^sensor\..*filter_life$/.test(entity.entity_id)))
  const running = fan?.state === 'on'
  const spent = filter !== null && filter <= 10
  return { running, filter, light: spent ? 'danger' : running ? 'cool' : 'off', title: filter === null ? 'Air purifier' : spent ? 'Change the air filter' : `Air filter ${Math.round(filter)}%`, detail: [spent ? `${Math.round(filter)}% left` : null, running ? 'Purifier running' : fan ? 'Purifier off' : 'No purifier reporting'].filter(Boolean).join(' · ') }
}

export function fridgeStory(entities: Entities): StageStory & { open: boolean } {
  const door = Array.from(entities.values()).find((entity) => /^binary_sensor\..*(refrigerator|fridge).*door/.test(entity.entity_id))
  const open = door?.state === 'on'
  const known = door && ['on', 'off'].includes(door.state)
  return { open, light: open ? 'warn' : 'off', title: open ? 'Fridge is open' : known ? 'Fridge is shut' : 'Fridge not reporting', detail: 'Right now' }
}

export function adguardStory(entities: Entities): StageStory & { on: boolean; percent: number | null } {
  const all = Array.from(entities.values())
  const percent = value(all.find((entity) => entity.entity_id.endsWith('_dns_queries_blocked_ratio')))
  const switched = all.find((entity) => /^switch\.(.*_)?adguard.*_protection$/.test(entity.entity_id))
  const on = switched?.state === 'on'
  return { on, percent, light: on ? 'good' : switched ? 'danger' : 'off', title: on && percent !== null ? `${Math.round(percent)}% blocked` : on ? 'Blocking' : switched ? 'Not blocking' : 'Not linked', detail: on ? 'Ads and trackers turned away' : switched ? 'Ads and trackers get through' : 'AdGuard is not in Home Assistant' }
}

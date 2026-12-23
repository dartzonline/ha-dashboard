import type { HAEntity } from './types'
import { dashboardSections } from './dashboardConfig'
import { friendlyName } from './entityNames'
import type { LaundryMachine, SilentDevice } from './useHouseChecks'
import type { StageLight } from './ui/DeviceStage'

/** What a page's picture shows, and the same thing in words. */
export interface StageStory { light: StageLight; title: string; detail: string }
export interface HouseStory extends StageStory {
  garage: 'open' | 'closed'
  door: 'open' | 'closed' | 'unsure'
  porch: boolean
  yard: boolean
  lit: boolean
}

const DOOR_CLASSES = new Set(['door', 'garage_door', 'window', 'opening'])
const APPLIANCE_DOOR = /refrigerat|fridge|freezer|washer|dryer|dishwasher|oven|microwave/i
/** Rooms and cupboards inside: not a way into the house (INSIDE_TERMS in backend/app/silence.py). */
const INSIDE = /pantry|closet|media|bedroom|bathroom|office|laundry/i
/** The car has its own page: it is mentioned here, but it does not light the house. */
const CAR = /volvo|vehicle|\bcar\b/i
const FRONT = /front|main[ _]door|entry/i
const GARAGE = /garage|ratgdo/i

/** The panel's own tile names say which light is the porch's; Home Assistant's often do not. */
const LABELS = new Map(dashboardSections.flatMap((section) => section.tiles.map((tile) => [tile.entityId, tile.label] as const)))
const nameList = (names: string[]) => names.length > 3 ? `${names.slice(0, 2).join(', ')} and ${names.length - 2} more` : names.join(', ')
const said = (entity: HAEntity) => `${entity.entity_id} ${friendlyName(entity)}`

/** The front of the house. Red for anything open, amber when a lock or door cannot be trusted, no light when calm. */
export function houseStory(entities: Map<string, HAEntity>, silent: ReadonlyMap<string, SilentDevice>): HouseStory {
  const everything = Array.from(entities.values())
  const all = everything.filter((entity) => !CAR.test(said(entity)))
  const carOpen = everything.some((entity) => entity.entity_id.startsWith('lock.') && entity.state === 'unlocked' && CAR.test(said(entity)))
  const car = carOpen ? ' · car unlocked' : ''
  const kind = (entity: HAEntity) => String(entity.attributes.device_class ?? '')
  const inDomain = (domain: string) => all.filter((entity) => entity.entity_id.startsWith(`${domain}.`))
  const locks = inDomain('lock').filter((entity) => !['unavailable', 'unknown'].includes(entity.state))
  const unlocked = locks.filter((entity) => ['unlocked', 'open', 'jammed'].includes(entity.state))
  const covers = inDomain('cover').filter((entity) => ['open', 'opening', 'closing'].includes(entity.state) && (GARAGE.test(said(entity)) || DOOR_CLASSES.has(kind(entity))))
  const openDoors = inDomain('binary_sensor').filter((entity) => entity.state === 'on' && DOOR_CLASSES.has(kind(entity)) && !APPLIANCE_DOOR.test(said(entity)))
  const doors = openDoors.filter((entity) => !INSIDE.test(said(entity)))
  const inside = openDoors.length - doors.length
  const leaks = inDomain('binary_sensor').filter((entity) => entity.state === 'on' && kind(entity) === 'moisture')
  const unsure = Array.from(silent.values()).filter((item) => ['lock', 'garage', 'door'].includes(item.kind))
  const lightsOn = inDomain('light').filter((entity) => entity.state === 'on')

  const picture = {
    garage: covers.some((entity) => GARAGE.test(said(entity))) ? 'open' as const : 'closed' as const,
    door: doors.some((entity) => FRONT.test(said(entity))) ? 'open' as const : unsure.some((item) => FRONT.test(`${item.entityId} ${item.name}`)) ? 'unsure' as const : 'closed' as const,
    porch: lightsOn.some((entity) => /porch/i.test(LABELS.get(entity.entity_id) ?? said(entity))),
    yard: all.some((entity) => /^(light|switch)\./.test(entity.entity_id) && entity.state === 'on' && /landscape|garden/i.test(LABELS.get(entity.entity_id) ?? said(entity))),
    lit: lightsOn.length > 0,
  }
  const open = [...covers, ...doors]
  if (leaks.length) return { ...picture, light: 'danger', title: 'Water leak', detail: nameList(leaks.map((entity) => friendlyName(entity))) }
  if (open.length || unlocked.length) {
    return {
      ...picture,
      light: 'danger',
      title: [open.length ? `${open.length} open` : null, unlocked.length ? `${unlocked.length} unlocked` : null].filter(Boolean).join(' · '),
      detail: `${nameList([...open, ...unlocked].map((entity) => friendlyName(entity)))}${unsure.length ? ` · ${unsure.length} not reporting` : ''}${car}`,
    }
  }
  if (unsure.length) return { ...picture, light: 'warn', title: `Check ${unsure.length} door${unsure.length === 1 ? '' : 's'}`, detail: `${nameList(unsure.map((item) => item.name))} not reporting${car}` }
  if (!locks.length) return { ...picture, light: 'off', title: 'Nothing reported open', detail: 'No lock is reporting' }
  return { ...picture, light: 'off', title: 'Closed and locked', detail: `${locks.length} lock${locks.length === 1 ? '' : 's'} · ${inside ? `${inside} inside door${inside === 1 ? '' : 's'} open` : 'no leaks'}${car}` }
}

/** Orange while heating, blue while cooling, nothing when the system rests. The thermostat's dial says it in words. */
export function climateLight(thermostat: HAEntity): { light: StageLight; windows: 'warm' | 'cool' | 'dark' } {
  const action = String(thermostat.attributes.hvac_action ?? '')
  if (['heating', 'preheating'].includes(action)) return { light: 'heat', windows: 'warm' }
  return action === 'cooling' ? { light: 'cool', windows: 'cool' } : { light: 'off', windows: 'dark' }
}

/** Green when a load is waiting, amber when it has waited long, blue while a machine runs. */
export function laundryLight(machines: LaundryMachine[]): StageLight {
  if (machines.some((machine) => machine.late)) return 'warn'
  if (machines.some((machine) => machine.status === 'waiting')) return 'good'
  return machines.some((machine) => machine.status === 'running') ? 'cool' : 'off'
}

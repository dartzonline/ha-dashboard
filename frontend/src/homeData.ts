import { isGadgetPart } from './longRunningLights'
import type { RegistrySnapshot } from './entityClassifier'
import type { HAEntity } from './types'

/** Speakers that always "play" (the Hatch's sound machine) are not worth a card. */
const ALWAYS_PLAYING = /hatch/i

export function playingMedia(entities: Map<string, HAEntity>) {
  return Array.from(entities.values())
    .filter((entity) => entity.entity_id.startsWith('media_player.') && ['playing', 'paused'].includes(entity.state) && !ALWAYS_PLAYING.test(entity.entity_id))
    .sort((a, b) => (a.state === 'playing' ? -1 : 1) - (b.state === 'playing' ? -1 : 1))
}

const DOOR_CLASSES = new Set(['door', 'window', 'opening', 'garage_door'])

export interface Room {
  id: string
  name: string
  lights: HAEntity[]
  switches: HAEntity[]
  temperature: number | null
  unit: string
  open: HAEntity[]
  unlocked: HAEntity[]
}

/** Devices grouped by Home Assistant area, keeping only rooms with something to show or switch. */
export function buildRooms(entities: Map<string, HAEntity>, registry: RegistrySnapshot | null): Room[] {
  if (!registry) return []
  const rooms = new Map<string, Room>()
  for (const [entityId, meta] of Object.entries(registry.entities)) {
    if (!meta.areaId || meta.disabled || meta.hidden || meta.category) continue
    const entity = entities.get(entityId)
    if (!entity || entity.state === 'unavailable') continue
    const room = rooms.get(meta.areaId) ?? { id: meta.areaId, name: registry.areas[meta.areaId] ?? meta.areaId, lights: [], switches: [], temperature: null, unit: '°', open: [], unlocked: [] }
    const domain = entityId.split('.')[0]
    const deviceClass = String(entity.attributes.device_class ?? '')
    if (domain === 'light') { if (!isGadgetPart(entityId) && !entityId.endsWith('_clock_display')) room.lights.push(entity) }
    else if (domain === 'switch') room.switches.push(entity)
    else if (domain === 'sensor' && deviceClass === 'temperature' && room.temperature === null) {
      const value = Number(entity.state)
      if (Number.isFinite(value)) { room.temperature = value; room.unit = String(entity.attributes.unit_of_measurement ?? '°') }
    } else if (domain === 'binary_sensor' && DOOR_CLASSES.has(deviceClass) && entity.state === 'on') room.open.push(entity)
    else if (domain === 'lock' && entity.state === 'unlocked') room.unlocked.push(entity)
    rooms.set(meta.areaId, room)
  }
  return Array.from(rooms.values())
    .filter((room) => room.lights.length || room.temperature !== null || room.open.length || room.unlocked.length)
    .sort((a, b) => b.lights.filter((light) => light.state === 'on').length - a.lights.filter((light) => light.state === 'on').length || a.name.localeCompare(b.name))
}

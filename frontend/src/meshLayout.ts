/** The shape of the moving network map: where each device sits in space and how a turn looks on screen. */

export type Link = 'wifi' | 'zigbee' | 'zwave' | 'thread' | 'bluetooth' | 'hub'

export interface MapNode {
  id: string
  name: string
  kind: 'router' | 'hub' | 'device'
  link: Link | null
  /** The hub or router it talks through. */
  parent: string | null
  area: string | null
}

export interface MapPayload { nodes: MapNode[]; counts: Partial<Record<Link, number>> }

export const LINKS: { id: Link; label: string }[] = [
  { id: 'wifi', label: 'Wi-Fi and wired' }, { id: 'zigbee', label: 'Zigbee' }, { id: 'zwave', label: 'Z-Wave' },
  { id: 'thread', label: 'Thread' }, { id: 'bluetooth', label: 'Bluetooth' }, { id: 'hub', label: 'On a hub, radio not stated' },
]

export interface Point { x: number; y: number; z: number }
export interface PlacedNode extends MapNode, Point { parentIndex: number }
export interface Layout { nodes: PlacedNode[]; rooms: [number, number][] }

const GOLDEN = Math.PI * (3 - Math.sqrt(5))

/** The i-th of n points spread evenly over a ball's surface. */
function spread(index: number, count: number): Point {
  const y = count === 1 ? 0 : 1 - ((index + 0.5) * 2) / count
  const ring = Math.sqrt(1 - y * y)
  return { x: Math.cos(GOLDEN * index) * ring, y, z: Math.sin(GOLDEN * index) * ring }
}

/** Router in the middle, its devices on a ball around it, and each hub inside that ball with its own cluster. */
export function layOut(nodes: MapNode[]): Layout {
  const index = new Map(nodes.map((node, at) => [node.id, at]))
  const placed: PlacedNode[] = nodes.map((node) => ({ ...node, x: 0, y: 0, z: 0, parentIndex: node.parent === null ? -1 : index.get(node.parent) ?? -1 }))
  const hubs = placed.filter((node) => node.kind === 'hub')
  hubs.forEach((hub, at) => {
    const turn = (at / hubs.length) * Math.PI * 2
    Object.assign(hub, { x: Math.cos(turn) * 0.62, y: hubs.length > 1 ? (at % 2 ? 0.26 : -0.26) : 0, z: Math.sin(turn) * 0.62 })
  })
  const families = new Map<number, PlacedNode[]>()
  for (const node of placed) if (node.kind === 'device') families.set(node.parentIndex, [...families.get(node.parentIndex) ?? [], node])
  for (const [parent, children] of families) {
    const home = placed[parent]
    const hub = home?.kind === 'hub'
    children.forEach((child, at) => {
      const way = spread(at, children.length)
      // Alternate depths, so a ball of devices reads as a volume and not a shell.
      const reach = hub ? 0.2 + 0.022 * Math.sqrt(children.length) + (at % 3) * 0.055 : 0.7 + ((at * 7) % 5) * 0.082
      child.x = (hub ? home.x : 0) + way.x * reach
      child.y = (hub ? home.y : 0) + way.y * reach
      child.z = (hub ? home.z : 0) + way.z * reach
    })
  }
  // Devices known to share a room are joined in a chain.
  const last = new Map<string, number>()
  const rooms: [number, number][] = []
  placed.forEach((node, at) => {
    if (!node.area || node.kind !== 'device') return
    const before = last.get(node.area)
    if (before !== undefined) rooms.push([before, at])
    last.set(node.area, at)
  })
  return { nodes: placed, rooms }
}

export interface Seen { x: number; y: number; /** 0 at the back, 1 at the front. */ near: number; scale: number }

/** Where a point lands on a canvas after turning (yaw) and tilting (pitch) the whole map. */
export function look(point: Point, yaw: number, pitch: number, width: number, height: number): Seen {
  const x = point.x * Math.cos(yaw) + point.z * Math.sin(yaw)
  const depth = point.z * Math.cos(yaw) - point.x * Math.sin(yaw)
  const y = point.y * Math.cos(pitch) - depth * Math.sin(pitch)
  const z = point.y * Math.sin(pitch) + depth * Math.cos(pitch)
  const scale = 3 / (3 - z * 0.75)
  const tall = height * 0.41
  // A wide canvas gets a wider ball, up to a point, so the labels have room.
  const wide = Math.min(width * 0.4, tall * 2)
  return { x: width / 2 + x * wide * scale, y: height / 2 + y * tall * scale, near: Math.max(0, Math.min(1, (z + 1.05) / 2.1)), scale }
}

/** A faint globe around the map, so that its turning can be seen even where there are few devices. */
export const GLOBE: Point[][] = [
  ...[-0.6, 0, 0.6].map((y) => Array.from({ length: 49 }, (_, at) => { const turn = (at / 48) * Math.PI * 2, ring = Math.sqrt(1 - y * y); return { x: Math.cos(turn) * ring, y, z: Math.sin(turn) * ring } })),
  ...[0, 1, 2, 3].map((slice) => Array.from({ length: 49 }, (_, at) => { const turn = (at / 48) * Math.PI * 2, side = (slice / 4) * Math.PI; return { x: Math.sin(turn) * Math.cos(side), y: Math.cos(turn), z: Math.sin(turn) * Math.sin(side) } })),
]

/** The device under a tap: the closest one within a finger's width, the nearer one when two overlap. */
export function under(seen: Seen[], x: number, y: number, reach = 26): number {
  let best = -1
  let score = reach
  seen.forEach((point, at) => {
    const gap = Math.hypot(point.x - x, point.y - y)
    if (gap <= reach && gap - point.near * 6 < score) { best = at; score = gap - point.near * 6 }
  })
  return best
}

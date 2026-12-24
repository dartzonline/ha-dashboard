import { expect, it } from 'vitest'
import { layOut, look, under, type MapNode } from './meshLayout'

const node = (id: string, kind: MapNode['kind'], parent: string | null, area: string | null = null): MapNode => ({ id, name: id, kind, link: parent ? 'wifi' : null, parent, area })
const NODES = [node('router', 'router', null), node('hub', 'hub', 'router'), node('lock', 'device', 'hub', 'Hall'), node('leak', 'device', 'hub'), node('lamp', 'device', 'hub', 'Hall'), node('phone', 'device', 'router'), node('tv', 'device', 'router')]

it('puts each device near what it talks through, and joins the ones that share a room', () => {
  const { nodes, rooms } = layOut(NODES)
  const gap = (a: number, b: number) => Math.hypot(nodes[a].x - nodes[b].x, nodes[a].y - nodes[b].y, nodes[a].z - nodes[b].z)
  expect(nodes[0]).toMatchObject({ x: 0, y: 0, z: 0, parentIndex: -1 })
  expect(gap(2, 1)).toBeLessThan(gap(2, 0))
  expect(gap(5, 0)).toBeGreaterThan(0.65)
  expect(rooms).toEqual([[2, 4]])
  expect(new Set(nodes.map((item) => `${item.x},${item.y},${item.z}`)).size).toBe(NODES.length)
})

it('keeps every device on the canvas however the map is turned', () => {
  const { nodes } = layOut([NODES[0], ...Array.from({ length: 90 }, (_, at) => node(`d${at}`, 'device', 'router'))])
  for (let yaw = 0; yaw < 6.3; yaw += 0.4) for (const pitch of [-0.7, 0, 0.7]) for (const item of nodes) {
    const seen = look(item, yaw, pitch, 800, 480)
    expect(seen.x > 4 && seen.x < 796 && seen.y > 4 && seen.y < 476).toBe(true)
  }
})

it('picks the nearer device under a finger, and nothing in empty space', () => {
  const seen = [{ x: 100, y: 100, near: 0.1, scale: 1 }, { x: 102, y: 100, near: 0.9, scale: 1 }]
  expect(under(seen, 100, 100)).toBe(1)
  expect(under(seen, 300, 300)).toBe(-1)
})

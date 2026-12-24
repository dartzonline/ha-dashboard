import { useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent } from 'react'
import { X } from 'lucide-react'
import { cachedJson, isAbortError } from './cachedFetch'
import { GLOBE, LINKS, layOut, look, under, type Link, type MapPayload, type PlacedNode, type Seen } from './meshLayout'
import { PagedList } from './ui/PagedList'
import { InlineError, LoadingState } from './ui/StateMessages'
import { useMediaQuery } from './ui/useMediaQuery'
import './NetworkMap.css'

const PATH = 'network/mesh'
const REFRESH_MS = 60_000
/** Thirty pictures a second looks smooth and leaves an old tablet time for everything else. */
const FRAME_MS = 32
const TURN_PER_MS = 0.00011

type Ink = Record<Link | 'text' | 'pane' | 'line' | 'danger' | 'router', string>

function readInk(element: Element): Ink {
  const style = getComputedStyle(element)
  const read = (name: string) => style.getPropertyValue(name).trim() || '#888'
  return { wifi: read('--map-wifi'), zigbee: read('--map-zigbee'), zwave: read('--map-zwave'), thread: read('--map-thread'), bluetooth: read('--map-bluetooth'), hub: read('--map-hub'), text: read('--text'), pane: read('--map-pane'), line: read('--muted'), danger: read('--danger'), router: read('--accent') }
}

/** Each radio has its own shape as well as its own colour. */
function trace(context: CanvasRenderingContext2D, link: Link | null, x: number, y: number, size: number) {
  context.beginPath()
  const sides = link === 'zigbee' ? 6 : link === 'zwave' ? 4 : link === 'thread' ? 3 : link === 'hub' ? 4 : 0
  if (!sides) { context.arc(x, y, size, 0, Math.PI * 2); return }
  const start = link === 'zwave' ? Math.PI / 4 : -Math.PI / 2
  const reach = size * (sides === 6 ? 1.12 : 1.3)
  for (let side = 0; side < sides; side += 1) {
    const turn = start + (side / sides) * Math.PI * 2
    context.lineTo(x + Math.cos(turn) * reach, y + Math.sin(turn) * reach)
  }
  context.closePath()
}

interface Scene { yaw: number; pitch: number; seen: Seen[]; time: number }

function draw(context: CanvasRenderingContext2D, width: number, height: number, nodes: PlacedNode[], rooms: [number, number][], scene: Scene, ink: Ink, chosen: string | null, only: Link | null, online: boolean | null) {
  context.clearRect(0, 0, width, height)
  const seen = nodes.map((node) => look(node, scene.yaw, scene.pitch, width, height))
  scene.seen = seen
  const picked = nodes.findIndex((node) => node.id === chosen)
  const shown = (node: PlacedNode) => !only || node.kind !== 'device' || node.link === only
  const touches = (at: number) => picked < 0 || at === picked || nodes[at].parentIndex === picked || nodes[picked].parentIndex === at
  const strength = (at: number) => (shown(nodes[at]) ? 1 : 0.1) * (touches(at) ? 1 : 0.35)

  context.lineWidth = 1
  context.strokeStyle = ink.line
  for (const ring of GLOBE) {
    const path = ring.map((point) => look(point, scene.yaw, scene.pitch, width, height))
    for (const front of [false, true]) {
      context.globalAlpha = front ? 0.2 : 0.08
      context.beginPath()
      for (let at = 1; at < path.length; at += 1) if (path[at].near >= 0.5 === front) { context.moveTo(path[at - 1].x, path[at - 1].y); context.lineTo(path[at].x, path[at].y) }
      context.stroke()
    }
  }
  context.setLineDash([2, 5])
  for (const [from, to] of rooms) {
    context.globalAlpha = 0.4 * Math.min(strength(from), strength(to))
    context.beginPath(); context.moveTo(seen[from].x, seen[from].y); context.lineTo(seen[to].x, seen[to].y); context.stroke()
  }
  context.setLineDash([])

  nodes.forEach((node, at) => {
    if (node.parentIndex < 0) return
    const from = seen[node.parentIndex]
    const to = seen[at]
    const near = (from.near + to.near) / 2
    const color = ink[node.link ?? 'hub']
    const cut = online === false && node.parentIndex === 0
    const trunk = node.kind === 'hub'
    context.globalAlpha = (0.16 + near * 0.42) * strength(at)
    context.strokeStyle = color
    context.lineWidth = trunk ? 2.6 : at === picked ? 2.4 : 0.8 + near * 0.7
    context.beginPath(); context.moveTo(from.x, from.y); context.lineTo(to.x, to.y); context.stroke()
    if (cut || !shown(node)) return
    // A spark on every line, half of them going out and half coming back.
    const step = (scene.time / (2600 + (at % 7) * 420) + at * 0.37) % 1
    const along = at % 2 ? step : 1 - step
    context.globalAlpha = (0.35 + near * 0.65) * strength(at)
    context.fillStyle = color
    context.beginPath(); context.arc(from.x + (to.x - from.x) * along, from.y + (to.y - from.y) * along, (trunk ? 3 : 1.7) * (0.6 + near * 0.6), 0, Math.PI * 2); context.fill()
  })

  const order = nodes.map((_, at) => at).sort((a, b) => seen[a].near - seen[b].near)
  for (const at of order) {
    const node = nodes[at]
    const { x, y, near, scale } = seen[at]
    const size = (node.kind === 'router' ? 17 : node.kind === 'hub' ? 12 : 5.6) * scale * (at === picked ? 1.35 : 1)
    const color = node.kind === 'router' ? (online === false ? ink.danger : ink.router) : node.kind === 'hub' ? ink.text : ink[node.link ?? 'hub']
    const alpha = strength(at) * (node.kind === 'device' ? 0.4 + near * 0.6 : 1)
    context.fillStyle = color
    if (node.kind !== 'device' || at === picked) {
      const pulse = node.kind === 'router' && online !== false ? (scene.time / 2400) % 1 : 0.35
      context.globalAlpha = alpha * 0.22 * (1 - pulse)
      context.beginPath(); context.arc(x, y, size * (1.3 + pulse * 1.5), 0, Math.PI * 2); context.fill()
    }
    // The pane's colour first, so a line behind a faded device does not show through it.
    context.globalAlpha = shown(node) ? 1 : 0.1
    context.fillStyle = ink.pane
    trace(context, node.kind === 'device' ? node.link : null, x, y, size + 1.5); context.fill()
    context.globalAlpha = alpha
    context.fillStyle = color
    trace(context, node.kind === 'device' ? node.link : null, x, y, size); context.fill()
    if (node.kind !== 'device') {
      context.globalAlpha = 0.9
      context.strokeStyle = ink.pane
      context.lineWidth = 2
      context.beginPath(); context.arc(x, y, size * 0.5, 0, Math.PI * 2); context.stroke()
    }
  }

  // Names: the chosen one, the router and hubs, then the devices nearest the viewer that still have room.
  const boxes: [number, number, number, number][] = []
  const rank = (at: number) => (at === picked ? 4 : nodes[at].kind === 'router' ? 3 : nodes[at].kind === 'hub' ? 2 : seen[at].near)
  let left = width < 520 ? 8 : 24
  context.textAlign = 'center'
  context.textBaseline = 'top'
  context.lineJoin = 'round'
  for (const at of [...order].sort((a, b) => rank(b) - rank(a))) {
    const node = nodes[at]
    if (!shown(node) || (node.kind === 'device' && at !== picked && (seen[at].near < 0.55 || left <= 0 || !touches(at)))) continue
    const strong = node.kind !== 'device' || at === picked
    context.font = `${strong ? 700 : 500} ${strong ? 14 : 12}px system-ui, sans-serif`
    const words = node.name.length > 22 ? `${node.name.slice(0, 21)}…` : node.name
    const half = context.measureText(words).width / 2 + 4
    const x = Math.max(half, Math.min(width - half, seen[at].x))
    const top = seen[at].y + (node.kind === 'router' ? 24 : node.kind === 'hub' ? 18 : 10) * seen[at].scale
    const box: [number, number, number, number] = [x - half, top - 2, x + half, top + 17]
    if (box[3] > height || (at !== picked && boxes.some((other) => box[0] < other[2] && box[2] > other[0] && box[1] < other[3] && box[3] > other[1]))) continue
    boxes.push(box)
    if (!strong) left -= 1
    context.globalAlpha = strong ? 1 : Math.min(1, (seen[at].near - 0.55) * 7)
    context.strokeStyle = ink.pane
    context.lineWidth = 4
    context.strokeText(words, x, top)
    context.fillStyle = ink.text
    context.fillText(words, x, top)
  }
  context.globalAlpha = 1
}

/** Every device in the house as a turning 3D map. Drag to spin it, tap a device to name it. */
export function NetworkMap({ online }: { online: boolean | null }) {
  const [payload, setPayload] = useState<MapPayload | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reload, setReload] = useState(0)
  const [chosen, setChosen] = useState<string | null>(null)
  const [only, setOnly] = useState<Link | null>(null)
  const still = useMediaQuery('(prefers-reduced-motion: reduce)')
  const canvas = useRef<HTMLCanvasElement>(null)
  const scene = useRef<Scene>({ yaw: 0.5, pitch: 0.28, seen: [], time: 0 })
  const drag = useRef<{ x: number; y: number; far: boolean } | null>(null)
  const repaint = useRef<() => void>(() => undefined)

  useEffect(() => {
    const abort = new AbortController()
    const read = (force: boolean) => cachedJson<MapPayload>(PATH, PATH, REFRESH_MS, { signal: abort.signal, force })
      .then((data) => {
        if (!Array.isArray(data?.nodes)) throw new Error('Unexpected answer')
        setPayload(data)
        setError(null)
      })
      .catch((problem: unknown) => { if (!isAbortError(problem)) setError(problem instanceof Error ? problem.message : 'Map unavailable') })
    void read(false)
    const timer = window.setInterval(() => void read(true), REFRESH_MS)
    return () => { abort.abort(); window.clearInterval(timer) }
  }, [reload])

  const layout = useMemo(() => layOut(payload?.nodes ?? []), [payload])
  const node = layout.nodes.find((item) => item.id === chosen) ?? null

  useEffect(() => {
    const element = canvas.current
    const context = element?.getContext('2d')
    if (!element || !context || !layout.nodes.length) return
    let width = 0
    let height = 0
    let frame = 0
    let before = 0
    let ink = readInk(element)
    let inkAt = 0
    const paint = () => { if (width && height) draw(context, width, height, layout.nodes, layout.rooms, scene.current, ink, chosen, only, online) }
    const size = () => {
      const ratio = Math.min(2, window.devicePixelRatio || 1)
      width = element.clientWidth
      height = element.clientHeight
      element.width = Math.round(width * ratio)
      element.height = Math.round(height * ratio)
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      paint()
    }
    const watch = new ResizeObserver(size)
    watch.observe(element)
    size()
    repaint.current = paint
    // Day turns to evening while the page is open; the colours follow.
    const recolor = window.setInterval(() => { ink = readInk(element); if (still) paint() }, 5000)
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick)
      if (now - before < FRAME_MS) return
      const passed = before ? Math.min(100, now - before) : 0
      before = now
      if (!inkAt) { ink = readInk(element); inkAt = now }
      scene.current.time += passed
      if (!drag.current && chosen === null) scene.current.yaw += passed * TURN_PER_MS
      paint()
    }
    if (!still) frame = requestAnimationFrame(tick)
    return () => { cancelAnimationFrame(frame); window.clearInterval(recolor); watch.disconnect() }
  }, [layout, chosen, only, online, still])

  const place = (event: PointerEvent<HTMLCanvasElement>) => { const box = event.currentTarget.getBoundingClientRect(); return { x: event.clientX - box.left, y: event.clientY - box.top } }
  const down = (event: PointerEvent<HTMLCanvasElement>) => { event.currentTarget.setPointerCapture?.(event.pointerId); drag.current = { ...place(event), far: false } }
  const move = (event: PointerEvent<HTMLCanvasElement>) => {
    const from = drag.current
    if (!from) return
    const to = place(event)
    if (!from.far && Math.hypot(to.x - from.x, to.y - from.y) < 8) return
    scene.current.yaw += (to.x - from.x) * 0.006
    scene.current.pitch = Math.max(-0.7, Math.min(0.7, scene.current.pitch - (to.y - from.y) * 0.004))
    drag.current = { ...to, far: true }
    if (still) repaint.current()
  }
  const up = (event: PointerEvent<HTMLCanvasElement>) => {
    const from = drag.current
    drag.current = null
    if (!from || from.far) return
    const { x, y } = place(event)
    const hit = under(scene.current.seen, x, y)
    setChosen(hit < 0 ? null : layout.nodes[hit].id)
  }

  const counts = payload?.counts ?? {}
  const kinds = LINKS.filter((link) => counts[link.id])
  const total = layout.nodes.length - 1
  const listed = layout.nodes.filter((item) => item.kind !== 'router' && (!only || item.link === only)).sort((a, b) => a.name.localeCompare(b.name))
  const parent = node && node.parentIndex >= 0 ? layout.nodes[node.parentIndex] : null
  const behind = node ? layout.nodes.filter((item) => item.parent === node.id).length : 0

  return (
    <div className="network-map">
      <div className="network-map-stage glass glass-card">
        {payload ? (
          <canvas ref={canvas} role="img" aria-label={`Map of ${total} devices: ${kinds.map((kind) => `${counts[kind.id]} ${kind.label}`).join(', ')}`}
            onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={() => { drag.current = null }} />
        ) : error ? <InlineError message={`Could not draw the map — ${error}`} onRetry={() => { setError(null); setReload((count) => count + 1) }} /> : <LoadingState label="Finding every device" />}
        {node ? (
          <div className="network-map-chosen" role="status">
            <strong>{node.name}</strong>
            <span>{[node.kind === 'router' ? `${behind} connections` : LINKS.find((link) => link.id === node.link)?.label, parent && `through ${parent.name}`, node.area, node.kind === 'hub' && `${behind} device${behind === 1 ? '' : 's'}`].filter(Boolean).join(' · ')}</span>
            <button type="button" onClick={() => setChosen(null)} aria-label="Let the map turn again"><X size={18} aria-hidden="true" /></button>
          </div>
        ) : payload && <p className="network-map-hint">Drag to turn. Tap a device to see what it is. Dotted lines join devices in the same room.</p>}
      </div>
      <div className="network-map-side glass glass-card">
        <h3 className="network-card-title">{payload ? `${total} devices` : 'Devices'}</h3>
        <div className="network-map-key" role="group" aria-label="Show one kind of connection">
          {kinds.map((kind) => (
            <button key={kind.id} type="button" aria-pressed={only === kind.id} onClick={() => { setOnly(only === kind.id ? null : kind.id); setChosen(null) }}>
              <i className={`is-${kind.id}`} style={{ '--mark': `var(--map-${kind.id})` } as CSSProperties} aria-hidden="true" /><span>{kind.label}</span><b>{counts[kind.id]}</b>
            </button>
          ))}
        </div>
        {payload && (
          <PagedList key={only ?? 'all'} label="Devices on the map" className="network-map-list" items={listed} render={(item) => (
            <li key={item.id}><button type="button" aria-pressed={item.id === chosen} onClick={() => setChosen(item.id === chosen ? null : item.id)}>
              <i className={`is-${item.link}`} style={{ '--mark': `var(--map-${item.link})` } as CSSProperties} aria-hidden="true" /><span>{item.name}</span>
            </button></li>
          )} />
        )}
      </div>
    </div>
  )
}

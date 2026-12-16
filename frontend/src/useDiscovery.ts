import { useCallback, useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'
import type { DashboardSection, TileConfig, TileKind } from './types'

export interface PendingDevice {
  key: string
  entityId: string
  label: string
  sectionId: string
  kind: TileKind
  icon: string
  area: string | null
  festive: boolean
  foundAt: number
}

export interface DiscoveredTile extends TileConfig {
  sectionId: string
}

interface DiscoveryState {
  pending: PendingDevice[]
  tiles: DiscoveredTile[]
  /** When each entity went unavailable or disappeared, in epoch seconds, as the add-on saw it. */
  offline: Record<string, number>
  /** Tiles taken off the dashboard because their device is gone. */
  hidden: string[]
  /** Entities not to ask about again before this time (epoch seconds). */
  keep: Record<string, number>
}

const EMPTY: DiscoveryState = { pending: [], tiles: [], offline: {}, hidden: [], keep: {} }
const DAY_S = 86_400
/** A device missing from Home Assistant is asked about after a day; one that is only offline, after a week. */
const MISSING_AFTER_S = DAY_S
const OFFLINE_AFTER_S = 7 * DAY_S

export interface StaleTile {
  entityId: string
  label: string
  sectionId: string
  missing: boolean
  /** Seconds gone, or null when it was already gone before the add-on started watching. */
  goneFor: number | null
}

/** Tiles whose device has been missing a day or offline a week, and nobody chose to keep. */
export function staleTiles(
  sections: DashboardSection[],
  entities: Map<string, { state: string }>,
  state: Pick<DiscoveryState, 'offline' | 'keep'>,
  nowS: number,
): StaleTile[] {
  const found: StaleTile[] = []
  const seen = new Set<string>()
  for (const section of sections) {
    for (const tile of section.tiles) {
      if (seen.has(tile.entityId) || (state.keep[tile.entityId] ?? 0) > nowS) continue
      seen.add(tile.entityId)
      const entity = entities.get(tile.entityId)
      const since = state.offline[tile.entityId]
      const goneFor = since === undefined ? null : nowS - since
      const stale = entity === undefined
        ? goneFor === null || goneFor >= MISSING_AFTER_S
        : entity.state === 'unavailable' && goneFor !== null && goneFor >= OFFLINE_AFTER_S
      if (stale) found.push({ entityId: tile.entityId, label: tile.label, sectionId: section.id, missing: entity === undefined, goneFor })
    }
  }
  return found
}

const POLL_MS = 60_000

/** Approved discovered tiles, laid over the saved layout without ever being written into it. */
export function withDiscovered(sections: DashboardSection[], tiles: DiscoveredTile[], hidden: string[] = []): DashboardSection[] {
  if (!tiles.length && !hidden.length) return sections
  const gone = new Set(hidden)
  return sections.map((section) => {
    const kept = gone.size ? { ...section, tiles: section.tiles.filter((tile) => !gone.has(tile.entityId)) } : section
    return withExtra(kept, tiles)
  })
}

function withExtra(section: DashboardSection, tiles: DiscoveredTile[]): DashboardSection {
  const extra = tiles
    .filter((tile) => tile.sectionId === section.id && !section.tiles.some((existing) => existing.entityId === tile.entityId))
    .map(({ entityId, label, kind, icon }) => ({ entityId, label, kind, icon }))
  return extra.length ? { ...section, tiles: [...section.tiles, ...extra] } : section
}

/** Devices the add-on found and is waiting to have approved, polled once a minute. */
export function useDiscovery() {
  const [state, setState] = useState<DiscoveryState>(EMPTY)

  const load = useCallback(async () => {
    try {
      const response = await fetch(apiUrl('discovery'), { signal: timeoutSignal(15_000) })
      if (response.ok) setState({ ...EMPTY, ...(await response.json()) })
    } catch {
      // The next poll tries again; a missed one only delays a prompt.
    }
  }, [])

  useEffect(() => {
    // Deferred so the first fetch's state update never lands inside the effect itself.
    const first = window.setTimeout(() => void load(), 0)
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [load])

  async function post(path: string, body: unknown, method = 'POST') {
    const response = await fetch(apiUrl(path), {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    if (!response.ok) throw await responseError(response, 'Could not save that choice')
    const data = await response.json()
    setState({ ...EMPTY, ...data })
  }

  return {
    pending: state.pending,
    tiles: state.tiles,
    offline: state.offline,
    hidden: state.hidden,
    keep: state.keep,
    hide: (entityId: string, hidden = true) => post('discovery/hide', { entityId, hidden }),
    keepTile: (entityId: string) => post('discovery/keep', { entityId }),
    approve: (key: string, sectionId: string, label: string) => post('discovery/approve', { key, sectionId, label }),
    dismiss: (key: string) => post('discovery/dismiss', { key }),
    removeTile: (entityId: string) => post(`discovery/tiles/${encodeURIComponent(entityId)}`, undefined, 'DELETE'),
  }
}

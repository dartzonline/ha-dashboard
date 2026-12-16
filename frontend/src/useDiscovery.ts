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
}

const POLL_MS = 60_000

/** Approved discovered tiles, laid over the saved layout without ever being written into it. */
export function withDiscovered(sections: DashboardSection[], tiles: DiscoveredTile[]): DashboardSection[] {
  if (!tiles.length) return sections
  return sections.map((section) => {
    const extra = tiles
      .filter((tile) => tile.sectionId === section.id && !section.tiles.some((existing) => existing.entityId === tile.entityId))
      .map(({ entityId, label, kind, icon }) => ({ entityId, label, kind, icon }))
    return extra.length ? { ...section, tiles: [...section.tiles, ...extra] } : section
  })
}

/** Devices the add-on found and is waiting to have approved, polled once a minute. */
export function useDiscovery() {
  const [state, setState] = useState<DiscoveryState>({ pending: [], tiles: [] })

  const load = useCallback(async () => {
    try {
      const response = await fetch(apiUrl('discovery'), { signal: timeoutSignal(15_000) })
      if (response.ok) setState(await response.json())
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
    setState({ pending: data.pending, tiles: data.tiles })
  }

  return {
    pending: state.pending,
    tiles: state.tiles,
    approve: (key: string, sectionId: string, label: string) => post('discovery/approve', { key, sectionId, label }),
    dismiss: (key: string) => post('discovery/dismiss', { key }),
    removeTile: (entityId: string) => post(`discovery/tiles/${encodeURIComponent(entityId)}`, undefined, 'DELETE'),
  }
}

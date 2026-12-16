import { useState } from 'react'
import { Unplug } from 'lucide-react'
import type { DashboardSection } from './types'
import type { StaleTile } from './useDiscovery'
import './DiscoveryPrompt.css'

interface StaleTilePromptProps {
  stale: StaleTile[]
  sections: DashboardSection[]
  onRemove: (entityId: string) => Promise<void>
  onUndo: (entityId: string) => Promise<void>
  onKeep: (entityId: string) => Promise<void>
}

function goneLabel(tile: StaleTile) {
  if (tile.goneFor === null) return tile.missing ? 'No longer in Home Assistant' : 'Offline'
  const days = Math.max(1, Math.floor(tile.goneFor / 86_400))
  return `${tile.missing ? 'Gone from Home Assistant' : 'Offline'} for ${days} day${days === 1 ? '' : 's'}`
}

/** Asks, one tile at a time, whether a device that has gone away should come off the dashboard. */
export function StaleTilePrompt({ stale, sections, onRemove, onUndo, onKeep }: StaleTilePromptProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [removed, setRemoved] = useState<StaleTile | null>(null)
  const current = stale[0]
  const pageName = (id: string) => sections.find((section) => section.id === id)?.label ?? id

  async function act(run: () => Promise<void>, after?: () => void) {
    setBusy(true)
    setError(null)
    try {
      await run()
      after?.()
    } catch (actError) {
      setError(actError instanceof Error ? actError.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  if (removed) {
    return (
      <div className="discovery-prompt glass-strong" role="status" data-swipe-ignore>
        <p className="discovery-title">Removed {removed.label} from {pageName(removed.sectionId)}</p>
        <div className="discovery-actions">
          <button type="button" onClick={() => { void onUndo(removed.entityId); setRemoved(null) }}>Undo</button>
          <button type="button" onClick={() => setRemoved(null)}>Done</button>
        </div>
      </div>
    )
  }
  if (!current) return null

  return (
    <section className="discovery-prompt glass-strong" aria-label="Device gone" data-swipe-ignore>
      <header>
        <Unplug size={18} aria-hidden="true" />
        <p className="discovery-title">{current.label} seems gone{stale.length > 1 ? ` · 1 of ${stale.length}` : ''}</p>
      </header>
      <p className="discovery-meta">{goneLabel(current)} · on {pageName(current.sectionId)} · {current.entityId}</p>
      {error && <p className="discovery-error" role="alert">{error}</p>}
      <div className="discovery-actions">
        <button type="button" className="is-primary" disabled={busy} onClick={() => void act(() => onRemove(current.entityId), () => {
          setRemoved(current)
          window.setTimeout(() => setRemoved((shown) => (shown === current ? null : shown)), 10_000)
        })}>Remove tile</button>
        <button type="button" disabled={busy} onClick={() => void act(() => onKeep(current.entityId))}>Keep</button>
      </div>
    </section>
  )
}

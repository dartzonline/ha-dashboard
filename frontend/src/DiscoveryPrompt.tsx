import { useState } from 'react'
import { Sparkles, X } from 'lucide-react'
import type { DashboardSection } from './types'
import type { PendingDevice } from './useDiscovery'
import './DiscoveryPrompt.css'

interface DiscoveryPromptProps {
  pending: PendingDevice[]
  sections: DashboardSection[]
  onApprove: (key: string, sectionId: string, label: string) => Promise<void>
  onDismiss: (key: string) => Promise<void>
  onUndo: (entityId: string) => Promise<void>
}

const PAGE_IDS = ['home', 'lights', 'security', 'climate', 'appliances', 'roborock', 'scenes']

/**
 * A new device asks before it joins the dashboard: its name, where it was found, a suggested page
 * that can be changed, and Add or Not now. After adding, Undo stays offered for a few seconds.
 */
export function DiscoveryPrompt({ pending, sections, onApprove, onDismiss, onUndo }: DiscoveryPromptProps) {
  const current = pending[0]
  const [choice, setChoice] = useState<{ key: string; sectionId: string; label: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [added, setAdded] = useState<{ entityId: string; label: string; page: string } | null>(null)

  const pages = sections.filter((section) => PAGE_IDS.includes(section.id))
  const pageName = (id: string) => sections.find((section) => section.id === id)?.label ?? id

  if (added) {
    return (
      <div className="discovery-prompt glass-strong" role="status" data-swipe-ignore>
        <p className="discovery-title">Added {added.label} to {added.page}</p>
        <div className="discovery-actions">
          <button type="button" onClick={() => { void onUndo(added.entityId); setAdded(null) }}>Undo</button>
          <button type="button" onClick={() => setAdded(null)}>Done</button>
        </div>
      </div>
    )
  }
  if (!current) return null

  const sectionId = choice?.key === current.key ? choice.sectionId : current.sectionId
  const label = choice?.key === current.key ? choice.label : current.label

  async function act(run: () => Promise<void>, after?: () => void) {
    setBusy(true)
    setError(null)
    try {
      await run()
      after?.()
      setChoice(null)
    } catch (actError) {
      setError(actError instanceof Error ? actError.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="discovery-prompt glass-strong" aria-label="New device found" data-swipe-ignore>
      <header>
        <Sparkles size={18} aria-hidden="true" />
        <p className="discovery-title">New device found{pending.length > 1 ? ` · 1 of ${pending.length}` : ''}</p>
        <button type="button" className="discovery-close" aria-label="Not now" onClick={() => void act(() => onDismiss(current.key))} disabled={busy}><X size={18} /></button>
      </header>
      <label className="discovery-field">Name
        <input value={label} maxLength={60} onChange={(event) => setChoice({ key: current.key, sectionId, label: event.target.value })} />
      </label>
      <p className="discovery-meta">{current.entityId}{current.area ? ` · ${current.area}` : ''}</p>
      <label className="discovery-field">Show on
        <select value={sectionId} onChange={(event) => setChoice({ key: current.key, sectionId: event.target.value, label })}>
          {pages.map((page) => <option key={page.id} value={page.id}>{page.label}</option>)}
        </select>
      </label>
      {error && <p className="discovery-error" role="alert">{error}</p>}
      <div className="discovery-actions">
        <button type="button" className="is-primary" disabled={busy || !label.trim()} onClick={() => void act(
          () => onApprove(current.key, sectionId, label.trim()),
          () => {
            const done = { entityId: current.entityId, label: label.trim(), page: pageName(sectionId) }
            setAdded(done)
            window.setTimeout(() => setAdded((shown) => (shown === done ? null : shown)), 10_000)
          },
        )}>Add to dashboard</button>
        <button type="button" disabled={busy} onClick={() => void act(() => onDismiss(current.key))}>Not now</button>
      </div>
    </section>
  )
}

import { useState } from 'react'
import { Sparkles, X } from 'lucide-react'
import type { DashboardSection } from './types'
import type { PendingDevice } from './useDiscovery'
import { addToHolidayLights, holidayOffer } from './useHolidayLights'
import './DiscoveryPrompt.css'

interface DiscoveryPromptProps {
  pending: PendingDevice[]
  sections: DashboardSection[]
  onApprove: (key: string, sectionId: string, label: string) => Promise<void>
  onDismiss: (key: string) => Promise<void>
  onUndo: (entityId: string) => Promise<void>
}

interface Added {
  entityId: string
  label: string
  page: string
  /** 'offer' shows the Holiday lights button; 'adding' and 'joined' follow a tap. */
  holiday?: 'offer' | 'adding' | 'joined' | 'failed'
}

const SHOW_ADDED_MS = 10_000
const SHOW_OFFER_MS = 30_000

const PAGE_IDS = ['home', 'lights', 'security', 'climate', 'appliances', 'roborock', 'scenes']

/**
 * A new device asks before it joins the dashboard: its name, where it was found, a suggested page
 * that can be changed, and Add or Not now. After adding, Undo stays offered for a few seconds, and a
 * festive device (a tree, a wreath, string lights) also gets "Add to Holiday lights".
 */
export function DiscoveryPrompt({ pending, sections, onApprove, onDismiss, onUndo }: DiscoveryPromptProps) {
  const current = pending[0]
  const [choice, setChoice] = useState<{ key: string; sectionId: string; label: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [added, setAdded] = useState<Added | null>(null)

  const pages = sections.filter((section) => PAGE_IDS.includes(section.id))
  const pageName = (id: string) => sections.find((section) => section.id === id)?.label ?? id

  const updateAdded = (entityId: string, change: Partial<Added>) =>
    setAdded((shown) => (shown?.entityId === entityId ? { ...shown, ...change } : shown))

  async function joinHolidayLights(shown: Added) {
    updateAdded(shown.entityId, { holiday: 'adding' })
    try {
      await addToHolidayLights(shown.entityId, shown.label.slice(0, 40))
      updateAdded(shown.entityId, { holiday: 'joined' })
      window.setTimeout(() => setAdded((now) => (now?.entityId === shown.entityId && now.holiday === 'joined' ? null : now)), SHOW_ADDED_MS)
    } catch {
      updateAdded(shown.entityId, { holiday: 'failed' })
    }
  }

  if (added) {
    const holiday = added.holiday
    return (
      <div className="discovery-prompt glass-strong" role="status" data-swipe-ignore>
        <p className="discovery-title">Added {added.label} to {added.page}</p>
        {holiday === 'joined' && <p className="discovery-meta">It will follow the Holiday lights schedule, sunset to sunrise.</p>}
        {holiday === 'failed' && <p className="discovery-error" role="alert">Could not add it to Holiday lights</p>}
        <div className="discovery-actions">
          {(holiday === 'offer' || holiday === 'adding' || holiday === 'failed') && (
            <button type="button" className="is-primary discovery-holiday" disabled={holiday === 'adding'} onClick={() => void joinHolidayLights(added)}>
              <Sparkles size={16} aria-hidden="true" /> Add to Holiday lights
            </button>
          )}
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
            const done: Added = { entityId: current.entityId, label: label.trim(), page: pageName(sectionId) }
            setAdded(done)
            const hide = (after: number) => window.setTimeout(() => setAdded((shown) => (shown?.entityId === done.entityId && shown.holiday !== 'adding' ? null : shown)), after)
            if (!current.festive) { hide(SHOW_ADDED_MS); return }
            void holidayOffer(done.entityId, done.label, true).then((offer) => {
              if (offer) updateAdded(done.entityId, { holiday: 'offer' })
              hide(offer ? SHOW_OFFER_MS : SHOW_ADDED_MS)
            }, () => hide(SHOW_ADDED_MS))
          },
        )}>Add to dashboard</button>
        <button type="button" disabled={busy} onClick={() => void act(() => onDismiss(current.key))}>Not now</button>
      </div>
    </section>
  )
}

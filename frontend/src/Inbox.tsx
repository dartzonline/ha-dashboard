import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Bell, BellRing, Check, CheckCheck, Info, OctagonAlert, X } from 'lucide-react'
import { friendlyName } from './entityNames'
import {
  acknowledge, fetchInbox, formatAgo, formatSince, groupBySeverity, markAllDone, markDone, severityHeadings, sourceLabel,
  useInboxCount,
} from './inboxApi'
import type { InboxItem, InboxListing, InboxSeverity } from './inboxApi'
import type { HAEntity } from './types'
import { useDialog } from './ui/useDialog'
import './Inbox.css'

type Entities = Map<string, HAEntity>

const severityIcons = { critical: OctagonAlert, warning: AlertTriangle, info: Info }

/** The top-bar bell. The badge is the number of open items; it turns red while any is critical. */
export function InboxButton({ entities }: { entities?: Entities }) {
  const counts = useInboxCount()
  const [open, setOpen] = useState(false)
  const openCount = counts?.open ?? 0
  const critical = (counts?.critical ?? 0) > 0
  const Icon = critical ? BellRing : Bell
  const label = openCount ? `Inbox, ${openCount} open` : 'Inbox'
  return (
    <>
      <button type="button" className={`topbar-chip inbox-button${critical ? ' is-critical' : ''}`} onClick={() => setOpen(true)} title={label} aria-label={label}>
        <Icon size={18} aria-hidden="true" />
        {openCount > 0 && <span className="inbox-badge" aria-hidden="true">{openCount > 99 ? '99+' : openCount}</span>}
      </button>
      {open && <InboxSheet entities={entities} onClose={() => setOpen(false)} />}
    </>
  )
}

function ItemRow({ item, entities, now, onDone }: { item: InboxItem; entities?: Entities; now: number; onDone?: (id: string) => void }) {
  const [expanded, setExpanded] = useState(false)
  const Icon = severityIcons[item.severity] ?? Info
  const entityName = item.entityId ? friendlyName(entities?.get(item.entityId), item.entityId) : null
  const repeats = item.count > 1 ? ` · ${item.count} times` : ''
  return (
    <li className={`inbox-item severity-${item.severity}`}>
      <button type="button" className="inbox-item-body" aria-expanded={entityName ? expanded : undefined} onClick={() => setExpanded(!expanded)}>
        <span className="inbox-item-icon" aria-hidden="true"><Icon size={20} /></span>
        <span className="inbox-item-text">
          <strong>{item.title}</strong>
          {item.message && <span>{item.message}</span>}
          <small>{sourceLabel(item.source)} · {item.doneAt ? `done ${formatAgo(item.doneAt, now)}` : formatAgo(item.updated, now)}{repeats}</small>
          {expanded && entityName && (
            <small className="inbox-item-entity">{entityName} · {item.doneAt ? 'lasted' : 'going on for'} {formatSince(item.created, item.doneAt ? new Date(item.doneAt).getTime() : now)}</small>
          )}
        </span>
      </button>
      {onDone && (
        <button type="button" className="inbox-done" onClick={() => onDone(item.id)} aria-label={`Mark "${item.title}" done`}>
          <Check size={18} aria-hidden="true" /><span>Done</span>
        </button>
      )}
    </li>
  )
}

/** Every alert in one sheet: open ones grouped by how urgent they are, and a Done history. */
export function InboxSheet({ entities, onClose }: { entities?: Entities; onClose: () => void }) {
  const ref = useDialog<HTMLElement>({ onClose })
  const [tab, setTab] = useState<'open' | 'done'>('open')
  const [listing, setListing] = useState<InboxListing | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState(() => Date.now())

  const load = useCallback(async () => {
    try {
      setListing(await fetchInbox())
      setError(null)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not load the inbox')
    }
    setNow(Date.now())
  }, [])

  useEffect(() => {
    let stopped = false
    const run = () => { if (!stopped) void load() }
    run()
    const timer = window.setInterval(run, 30_000)
    return () => { stopped = true; window.clearInterval(timer) }
  }, [load])

  async function act(action: () => Promise<void>) {
    try {
      await action()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not update the inbox')
    }
    await load()
  }

  const openItems = listing?.open ?? []
  const doneItems = listing?.done ?? []

  return (
    <div className="detail-backdrop" role="presentation" onClick={onClose}>
      <section ref={ref} className="detail-sheet glass-strong inbox-sheet" role="dialog" aria-modal="true" aria-labelledby="inbox-title" onClick={(event) => event.stopPropagation()}>
        <div className="sheet-handle" aria-hidden="true" />
        <header>
          <span className="detail-icon"><Bell size={24} aria-hidden="true" /></span>
          <div><p>{listing ? (openItems.length ? `${openItems.length} open` : 'All clear') : 'Loading…'}</p><h2 id="inbox-title">Inbox</h2></div>
          <button type="button" className="sheet-close" data-autofocus onClick={onClose} title="Close" aria-label="Close inbox"><X size={20} aria-hidden="true" /></button>
        </header>

        <div className="inbox-tabs" role="tablist" aria-label="Inbox">
          <button type="button" role="tab" aria-selected={tab === 'open'} className={tab === 'open' ? 'active' : ''} onClick={() => setTab('open')}>Open{openItems.length ? ` (${openItems.length})` : ''}</button>
          <button type="button" role="tab" aria-selected={tab === 'done'} className={tab === 'done' ? 'active' : ''} onClick={() => setTab('done')}>Done</button>
        </div>

        {error && <p className="detail-error" role="alert">{error}</p>}

        {listing && tab === 'open' && (
          openItems.length === 0
            ? <p className="inbox-empty">Nothing needs you right now.</p>
            : groupBySeverity(openItems).map((group) => (
              <section key={group.severity} className="inbox-group" aria-label={severityHeadings[group.severity]}>
                <h3 className="detail-subheading">{severityHeadings[group.severity]}</h3>
                <ul className="inbox-list">
                  {group.items.map((item) => <ItemRow key={item.id} item={item} entities={entities} now={now} onDone={(id) => void act(() => markDone(id))} />)}
                </ul>
              </section>
            ))
        )}

        {listing && tab === 'done' && (
          doneItems.length === 0
            ? <p className="inbox-empty">Nothing marked done yet.</p>
            : <ul className="inbox-list">{doneItems.map((item) => <ItemRow key={item.id} item={item} entities={entities} now={now} />)}</ul>
        )}

        {listing && tab === 'open' && openItems.length > 1 && (
          <footer className="inbox-footer">
            <button type="button" className="detail-action" onClick={() => void act(markAllDone)}><CheckCheck size={18} aria-hidden="true" /><span>Mark all done</span></button>
          </footer>
        )}
      </section>
    </div>
  )
}

const bannerTone: Record<InboxSeverity, string> = { critical: 'tone-danger', warning: 'tone-warn', info: 'tone-warn' }

/** Critical alerts stay across the top of the panel until someone taps "Got it". */
export function InboxBanner() {
  const counts = useInboxCount()
  const [hidden, setHidden] = useState<string[]>([])
  const items = (counts?.bannerItems ?? []).filter((item) => !hidden.includes(item.id))
  const item = items[0]
  if (!item) return null
  const tappedAway = (counts?.bannerItems ?? []).length - items.length
  const others = Math.max(0, (counts?.banner ?? items.length) - tappedAway - 1)
  const gotIt = () => {
    setHidden((current) => [...current, item.id])
    void acknowledge(item.id).catch(() => setHidden((current) => current.filter((id) => id !== item.id)))
  }
  return (
    <div className={`status-banner glass-strong ${bannerTone[item.severity]} inbox-banner`} role="alert">
      <OctagonAlert size={22} aria-hidden="true" />
      <span>
        <strong>{item.title}</strong>
        {item.message && <> · {item.message}</>}
        {others > 0 && <small> (+{others} more in the inbox)</small>}
      </span>
      <button type="button" className="detail-action" onClick={gotIt}>Got it</button>
    </div>
  )
}

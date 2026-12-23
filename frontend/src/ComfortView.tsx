import { useCallback, useEffect, useState } from 'react'
import { ArrowDownRight, ArrowUpRight, Check, Equal, Hourglass, Plus, Thermometer, WifiOff, X } from 'lucide-react'
import { readHouse, sendHouse } from './useHouseChecks'
import { EmptyState, InlineError, LoadingState } from './ui/StateMessages'
import { GlassCard, PageFrame } from './ui/PageFrame'
import './ComfortView.css'

interface Change { id: string; label: string; date: string; verdict: 'waiting' | 'better' | 'worse' | 'same'; before: number | null; after: number | null }
export interface ComfortRoom {
  entityId: string
  label: string
  current: number | null
  offset: number | null
  parts: Record<string, number>
  status: 'warm' | 'cool' | 'balanced' | 'stale'
  advice: string
  frozenSince: string | null
  daily: { date: string; gap: number | null }[]
  changes: Change[]
}
export interface ComfortReport {
  unit: string | null
  reference: { label: string; current: number | null } | null
  referenceFrozenSince: string | null
  rooms: ComfortRoom[]
  actions: { id: string; label: string }[]
}

const day = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString([], { month: 'short', day: 'numeric' })
const VERDICT = {
  waiting: { icon: Hourglass, words: () => 'Too soon to tell' },
  better: { icon: Check, words: (change: Change) => `Better: ${change.before}° off, now ${change.after}°` },
  worse: { icon: ArrowUpRight, words: (change: Change) => `Worse: ${change.before}° off, now ${change.after}°` },
  same: { icon: Equal, words: () => 'Made no real difference' },
}

function gapWords(room: ComfortRoom) {
  if (room.offset === null) return 'No recent readings'
  const size = Math.abs(room.offset)
  return size < 1 ? 'Same as the thermostat' : `${size.toFixed(size < 10 ? 1 : 0)}° ${room.offset > 0 ? 'warmer' : 'cooler'}`
}

/** Four weeks of daily gaps: bars above the line are warmer than the thermostat, below it cooler. */
function GapBars({ room, top }: { room: ComfortRoom; top: number }) {
  const known = room.daily.filter((item) => item.gap !== null)
  return (
    <div className="comfort-bars" role="img" aria-label={known.length ? `${room.label} against the thermostat over four weeks, from ${Math.min(...known.map((item) => item.gap!))} to ${Math.max(...known.map((item) => item.gap!))} degrees` : `${room.label}: no comparison yet`}>
      {room.daily.map((item) => (
        <span key={item.date} title={item.gap === null ? `${day(item.date)}: no reading` : `${day(item.date)}: ${item.gap > 0 ? '+' : ''}${item.gap}°`}>
          {item.gap === null ? <i className="is-missing" /> : (
            <i className={item.gap >= 0 ? 'is-warm' : 'is-cool'} style={{ height: `${Math.max(2, Math.min(50, (Math.abs(item.gap) / top) * 50))}%` }} />
          )}
        </span>
      ))}
    </div>
  )
}

export function ComfortView() {
  const [report, setReport] = useState<ComfortReport | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try { setReport(await readHouse<ComfortReport>('comfort')); setError(null) } catch (failure) { setError(failure instanceof Error ? failure.message : 'Could not read the rooms') }
  }, [])
  useEffect(() => {
    const first = window.setTimeout(() => void load(), 0)
    const timer = window.setInterval(() => void load(), 10 * 60_000)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [load])

  async function change(work: Promise<ComfortReport>) {
    setBusy(true)
    try { setReport(await work); setAdding(false); setError(null) } catch (failure) { setError(failure instanceof Error ? failure.message : 'That did not save') } finally { setBusy(false) }
  }

  if (!report) return <PageFrame title="Comfort" icon={<Thermometer />}>{error ? <InlineError message={error} onRetry={() => void load()} /> : <LoadingState label="Comparing the rooms" />}</PageFrame>
  if (!report.rooms.length) return <PageFrame title="Comfort" icon={<Thermometer />}><EmptyState title="Needs at least two room temperature sensors" /></PageFrame>

  const room = report.rooms.find((item) => item.entityId === selected) ?? report.rooms[0]
  const top = Math.max(6, ...report.rooms.flatMap((item) => item.daily.map((point) => Math.abs(point.gap ?? 0))))
  const parts = Object.entries(room.parts)

  return (
    <PageFrame title="Comfort" icon={<Thermometer />} className="comfort-view" meta={`Each room against the thermostat${report.reference?.current != null && !report.referenceFrozenSince ? `, now ${Math.round(report.reference.current)}°` : ''} · four weeks`}>
      {error && <InlineError message={error} />}
      {report.referenceFrozenSince && <p className="comfort-warning"><WifiOff size={18} aria-hidden="true" />The thermostat hasn&apos;t sent a new reading since {day(report.referenceFrozenSince)}, so days after that can&apos;t be compared.</p>}
      <div className="comfort-layout">
        <ul className="comfort-rooms glass" aria-label="Rooms">
          {report.rooms.map((item) => (
            <li key={item.entityId}>
              <button type="button" className={`is-${item.status}`} aria-pressed={item === room} onClick={() => { setSelected(item.entityId); setAdding(false) }}>
                <span className="comfort-room-name"><strong>{item.label}</strong><small>{item.frozenSince ? `Not reporting since ${day(item.frozenSince)}` : gapWords(item)}</small></span>
                <GapBars room={item} top={top} />
                <span className="comfort-now reading">{item.current === null || item.frozenSince ? '--' : `${Math.round(item.current)}°`}</span>
              </button>
            </li>
          ))}
        </ul>
        <GlassCard as="section" className="comfort-detail" aria-label={`${room.label} in detail`}>
          <header><h3>{room.label}</h3><strong className="comfort-gap">{room.offset !== null && Math.abs(room.offset) >= 1 && (room.offset > 0 ? <ArrowUpRight size={24} aria-hidden="true" /> : <ArrowDownRight size={24} aria-hidden="true" />)}{gapWords(room)}</strong><p>{room.advice}</p></header>
          {parts.length > 0 && (
            <dl className="comfort-parts">
              {parts.map(([name, gap]) => <div key={name}><dt>{name.charAt(0).toUpperCase() + name.slice(1)}</dt><dd className="reading">{gap > 0 ? '+' : ''}{gap.toFixed(1)}°</dd></div>)}
            </dl>
          )}
          <div className="comfort-changes">
            <div className="comfort-changes-head"><h4>What you tried</h4>{!adding && !room.frozenSince && <button type="button" className="btn" onClick={() => setAdding(true)}><Plus size={16} aria-hidden="true" />I changed something</button>}</div>
            {adding ? (
              <div className="comfort-options">
                {report.actions.map((action) => <button type="button" key={action.id} className="btn" disabled={busy} onClick={() => void change(sendHouse<ComfortReport>('comfort/changes', 'POST', { entityId: room.entityId, action: action.id }))}>{action.label}</button>)}
                <button type="button" className="btn" disabled={busy} onClick={() => setAdding(false)}>Cancel</button>
              </div>
            ) : room.changes.length === 0 ? <p className="comfort-hint">{room.frozenSince ? 'Fix the sensor first, then try a change here.' : 'Open a vent or move the blinds, note it here, and in a few days this says whether it helped.'}</p> : (
              <ul>
                {room.changes.map((item) => {
                  const Icon = VERDICT[item.verdict].icon
                  return <li key={item.id} className={`is-${item.verdict}`}><Icon size={18} aria-hidden="true" /><span><strong>{item.label}</strong><small>{day(item.date)} · {VERDICT[item.verdict].words(item)}</small></span><button type="button" disabled={busy} aria-label={`Remove ${item.label}`} onClick={() => void change(sendHouse<ComfortReport>(`comfort/changes/${encodeURIComponent(item.id)}`, 'DELETE'))}><X size={16} aria-hidden="true" /></button></li>
                })}
              </ul>
            )}
          </div>
        </GlassCard>
      </div>
    </PageFrame>
  )
}

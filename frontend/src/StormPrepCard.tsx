import { useState } from 'react'
import { ChevronRight, Circle, CircleAlert, CircleCheck, CircleHelp, CloudLightning, Snowflake, Umbrella, Wind, X, type LucideIcon } from 'lucide-react'
import { sendHouse, type PrepRow, type StormPrep } from './useHouseChecks'
import { useDialog } from './ui/useDialog'
import './HouseCheckCard.css'

const ICON = { ok: CircleCheck, todo: CircleAlert, unsure: CircleHelp }
const WEATHER: Record<string, LucideIcon> = { wind: Wind, storm: CloudLightning, rain: Umbrella, freeze: Snowflake, snow: Snowflake, ice: Snowflake }

function left(rows: PrepRow[]) {
  const open = rows.filter((row) => row.status !== 'ok').length
  return open ? `${open} thing${open === 1 ? '' : 's'} to do` : 'Ready for it'
}

/** Home's card while wind, a freeze or a storm is close. */
export function StormPrepCard({ prep, onOpen }: { prep: StormPrep; onOpen: () => void }) {
  const Icon = WEATHER[prep.weather[0]?.kind] ?? CloudLightning
  return (
    <button type="button" className="review-teaser house-check" onClick={onOpen}>
      <span className="glance-label"><Icon size={18} aria-hidden="true" />Storm prep · {left(prep.rows)}</span>
      <strong>{prep.weather[0]?.title}</strong>
      <span className="house-check-chips">
        {prep.rows.slice(0, 3).map((row) => {
          const RowIcon = ICON[row.status]
          return <span key={row.id} className={`is-${row.status}`}><RowIcon size={15} aria-hidden="true" />{row.label}</span>
        })}
      </span>
      <ChevronRight className="review-teaser-go" size={20} aria-hidden="true" />
    </button>
  )
}

/** The checklist. What the panel sees for itself is only shown; the rest is ticked off by hand. */
export function StormPrepSheet({ prep, onChanged, onClose }: { prep: StormPrep; onChanged: (prep: StormPrep) => void; onClose: () => void }) {
  const ref = useDialog<HTMLElement>({ onClose })
  const [busy, setBusy] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const Icon = WEATHER[prep.weather[0]?.kind] ?? CloudLightning

  async function tick(row: PrepRow) {
    setBusy(row.id)
    setMessage(null)
    try {
      onChanged(await sendHouse<StormPrep>(`storm/${row.id}`, 'POST', { done: row.status !== 'ok' }))
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'That did not work')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="detail-backdrop" role="presentation" onClick={onClose}>
      <section ref={ref} className={`detail-sheet glass-strong house-check-sheet${prep.rows.length > 6 ? ' is-long' : ''}`} role="dialog" aria-modal="true" aria-labelledby="storm-title" onClick={(event) => event.stopPropagation()}>
        <div className="sheet-handle" aria-hidden="true" />
        <header>
          <span className="detail-icon"><Icon size={24} aria-hidden="true" /></span>
          <div><p>Storm prep · {left(prep.rows)}</p><h2 id="storm-title">{prep.weather[0]?.title ?? 'The weather has passed'}</h2></div>
          <button type="button" className="sheet-close" data-autofocus onClick={onClose} aria-label="Close"><X size={20} aria-hidden="true" /></button>
        </header>
        {prep.weather.length > 1 && <p className="house-check-note">Also {prep.weather.slice(1).map((item) => item.title).join(' · ')}</p>}
        <ul className="house-check-list">
          {prep.rows.map((row) => {
            const RowIcon = row.byHand && row.status === 'todo' ? Circle : ICON[row.status]
            const copy = <><RowIcon size={20} aria-hidden="true" /><span><strong>{row.label}</strong>{row.detail && <small>{row.detail}</small>}</span></>
            return (
              <li key={row.id} className={`is-${row.status}${row.byHand ? ' is-by-hand' : ''}`}>
                {row.byHand ? <button type="button" role="checkbox" aria-checked={row.status === 'ok'} disabled={busy === row.id} onClick={() => void tick(row)}>{copy}</button> : copy}
              </li>
            )
          })}
        </ul>
        {message && <p className="house-check-note" role="status">{message}</p>}
      </section>
    </div>
  )
}

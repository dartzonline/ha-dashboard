import { useState } from 'react'
import { ChevronRight, CircleAlert, CircleCheck, CircleHelp, Moon, ShieldCheck, Sunrise, X } from 'lucide-react'
import { sendHouse, type CheckRow, type Evening, type Leaving } from './useHouseChecks'
import { useDialog } from './ui/useDialog'
import './HouseCheckCard.css'

const ICON = { ok: CircleCheck, todo: CircleAlert, unsure: CircleHelp }

function headline(rows: CheckRow[], done: string) {
  const open = rows.filter((row) => row.status !== 'ok').length
  return open ? `${open} thing${open === 1 ? '' : 's'} to check` : done
}

interface HouseCheckProps {
  kind: 'bedtime' | 'leaving'
  evening: Evening | null
  leaving: Leaving | null
  onChanged: (evening?: Evening) => void
}

/** Home's card for the time of day: closing up in the evening, or what to know before leaving. */
export function HouseCheckCard(props: HouseCheckProps) {
  const [open, setOpen] = useState(false)
  const bedtime = props.kind === 'bedtime'
  const rows = (bedtime ? props.evening?.rows : props.leaving?.rows) ?? []
  const Icon = bedtime ? Moon : Sunrise
  return (
    <>
      <button type="button" className="review-teaser house-check" onClick={() => setOpen(true)}>
        <span className="glance-label"><Icon size={18} aria-hidden="true" />{bedtime ? 'Before bed' : `Before you leave${props.leaving?.usual ? ` · usually ${props.leaving.usual}` : ''}`}</span>
        <strong>{headline(rows, bedtime ? 'The house is closed up' : 'Ready to go')}</strong>
        <span className="house-check-chips">
          {rows.slice(0, 4).map((row) => {
            const RowIcon = ICON[row.status]
            return <span key={row.id} className={`is-${row.status}`}><RowIcon size={15} aria-hidden="true" />{row.label}</span>
          })}
        </span>
        <ChevronRight className="review-teaser-go" size={20} aria-hidden="true" />
      </button>
      {open && <HouseCheckSheet {...props} rows={rows} onClose={() => setOpen(false)} />}
    </>
  )
}

export function HouseCheckSheet({ kind, evening, rows, onChanged, onClose }: HouseCheckProps & { rows: CheckRow[]; onClose: () => void }) {
  const ref = useDialog<HTMLElement>({ onClose })
  const [phase, setPhase] = useState<'idle' | 'armed' | 'working'>('idle')
  const [message, setMessage] = useState<string | null>(null)
  const bedtime = kind === 'bedtime'
  const canFix = bedtime ? Boolean(evening?.canFix) : rows.some((row) => row.id === 'left' && row.status === 'todo')

  async function closeUp() {
    if (phase !== 'armed') { setPhase('armed'); return }
    setPhase('working')
    setMessage(null)
    try {
      if (bedtime) {
        const result = await sendHouse<Evening & { sent: number; failures: unknown[] }>('actions/bedtime', 'POST', { confirm: true })
        const unsure = result.rows.some((row) => row.status === 'unsure')
        setMessage(result.failures.length ? 'Some devices could not be reached.' : unsure ? 'Done. Check the doors marked with a question by hand.' : 'Done. Everything that can be closed is closed.')
        onChanged(result)
      } else {
        const result = await sendHouse<{ secured: string[]; failures: unknown[] }>('actions/secure-house', 'POST', { confirm: true })
        setMessage(result.failures.length ? 'Some devices could not be reached.' : 'Done. Doors locked, lights and media off.')
        onChanged()
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'That did not work')
    } finally {
      setPhase('idle')
    }
  }

  return (
    <div className="detail-backdrop" role="presentation" onClick={onClose}>
      <section ref={ref} className="detail-sheet glass-strong house-check-sheet" role="dialog" aria-modal="true" aria-labelledby="house-check-title" onClick={(event) => event.stopPropagation()}>
        <div className="sheet-handle" aria-hidden="true" />
        <header>
          <span className="detail-icon">{bedtime ? <Moon size={24} aria-hidden="true" /> : <Sunrise size={24} aria-hidden="true" />}</span>
          <div><p>{bedtime ? 'Before bed' : 'Before you leave'}</p><h2 id="house-check-title">{headline(rows, bedtime ? 'The house is closed up' : 'Ready to go')}</h2></div>
          <button type="button" className="sheet-close" data-autofocus onClick={onClose} aria-label="Close"><X size={20} aria-hidden="true" /></button>
        </header>
        <ul className="house-check-list">
          {rows.map((row) => {
            const RowIcon = ICON[row.status]
            return <li key={row.id} className={`is-${row.status}`}><RowIcon size={20} aria-hidden="true" /><span><strong>{row.label}</strong>{row.detail && <small>{row.detail}</small>}</span></li>
          })}
        </ul>
        {message && <p className="house-check-note" role="status">{message}</p>}
        {canFix && (
          <button type="button" className={`detail-action ${phase === 'armed' ? 'is-armed' : 'primary'} house-check-fix`} disabled={phase === 'working'} onClick={() => void closeUp()}>
            <ShieldCheck size={18} aria-hidden="true" />
            <span>{phase === 'working' ? 'Closing up…' : phase === 'armed' ? 'Tap again to confirm' : bedtime ? 'Lock up and turn everything off' : 'Lock doors and turn lights off'}</span>
          </button>
        )}
      </section>
    </div>
  )
}

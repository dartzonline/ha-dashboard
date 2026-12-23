import { useState } from 'react'
import { Check, WashingMachine, X } from 'lucide-react'
import { sendHouse, type LaundryMachine } from './useHouseChecks'
import { useDialog } from './ui/useDialog'
import './HouseCheckCard.css'

export function LaundrySheet({ machines, onChanged, onClose }: { machines: LaundryMachine[]; onChanged: (machines: LaundryMachine[]) => void; onClose: () => void }) {
  const ref = useDialog<HTMLElement>({ onClose })
  const [busy, setBusy] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  async function emptied(machine: LaundryMachine) {
    setBusy(machine.id)
    setMessage(null)
    try {
      const { machines: next } = await sendHouse<{ machines: LaundryMachine[] }>(`laundry/${encodeURIComponent(machine.id)}/emptied`, 'POST')
      onChanged(next)
      if (!next.some((item) => item.status === 'waiting')) onClose()
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'That did not work')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="detail-backdrop" role="presentation" onClick={onClose}>
      <section ref={ref} className="detail-sheet glass-strong house-check-sheet" role="dialog" aria-modal="true" aria-labelledby="laundry-title" onClick={(event) => event.stopPropagation()}>
        <div className="sheet-handle" aria-hidden="true" />
        <header>
          <span className="detail-icon"><WashingMachine size={24} aria-hidden="true" /></span>
          <div><p>Washer and dryer</p><h2 id="laundry-title">Laundry</h2></div>
          <button type="button" className="sheet-close" data-autofocus onClick={onClose} aria-label="Close"><X size={20} aria-hidden="true" /></button>
        </header>
        <ul className="house-check-list">
          {machines.map((machine) => (
            <li key={machine.id} className="laundry-row">
              <WashingMachine size={20} aria-hidden="true" />
              <span><strong>{machine.name}{machine.status === 'waiting' ? ' is done' : ''}</strong><small>{machine.detail}</small></span>
              {machine.status === 'waiting' && (
                <button type="button" className="detail-action primary" disabled={busy === machine.id} onClick={() => void emptied(machine)}><Check size={18} aria-hidden="true" /><span>I emptied it</span></button>
              )}
            </li>
          ))}
        </ul>
        {message && <p className="house-check-note" role="status">{message}</p>}
      </section>
    </div>
  )
}

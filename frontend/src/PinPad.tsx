import { useEffect, useRef, useState } from 'react'
import { Delete, KeyRound } from 'lucide-react'
import { useDialog } from './ui/useDialog'
import './PinPad.css'

export type PinResult =
  | { ok: true }
  | { ok: false; message: string; lockedForSeconds?: number }

interface PinPadProps {
  title: string
  hint?: string
  /** Checks the PIN. A failure shakes the dots and shows `message`; `lockedForSeconds` disables the keys and counts down. */
  onSubmit: (pin: string) => Promise<PinResult>
  onCancel: () => void
  /** Starts locked, e.g. when the server already says to wait. */
  lockedForSeconds?: number
}

const MIN = 4
const MAX = 8
const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9']

/** A big number pad for the wall: dots, Cancel, a shake on a wrong PIN, and a countdown after too many. */
export function PinPad({ title, hint, onSubmit, onCancel, lockedForSeconds = 0 }: PinPadProps) {
  const ref = useDialog<HTMLElement>({ onClose: onCancel, idleMs: 60_000 })
  const [pin, setPin] = useState('')
  const [message, setMessage] = useState<string | null>(null)
  const [shakes, setShakes] = useState(0)
  const [busy, setBusy] = useState(false)
  const [lockedUntil, setLockedUntil] = useState(() => (lockedForSeconds > 0 ? Date.now() + lockedForSeconds * 1000 : 0))
  const [now, setNow] = useState(() => Date.now())
  const submitting = useRef(false)

  const waitSeconds = Math.max(0, Math.ceil((lockedUntil - now) / 1000))
  const locked = waitSeconds > 0

  useEffect(() => {
    if (!lockedUntil) return
    const timer = window.setInterval(() => {
      const moment = Date.now()
      setNow(moment)
      if (moment >= lockedUntil) { setLockedUntil(0); setMessage(null) }
    }, 250)
    return () => window.clearInterval(timer)
  }, [lockedUntil])

  async function submit(value = pin) {
    if (submitting.current || locked || value.length < MIN) return
    submitting.current = true
    setBusy(true)
    try {
      const result = await onSubmit(value)
      setPin('')
      if (result.ok) return
      setMessage(result.message)
      setShakes((count) => count + 1)
      if (result.lockedForSeconds) { setLockedUntil(Date.now() + result.lockedForSeconds * 1000); setNow(Date.now()) }
    } catch {
      setPin('')
      setMessage('Could not check the PIN. Try again.')
    } finally {
      submitting.current = false
      setBusy(false)
    }
  }

  function press(digit: string) {
    if (locked || busy) return
    setMessage(null)
    setPin((current) => (current.length < MAX ? current + digit : current))
  }

  function back() {
    if (!locked && !busy) setPin((current) => current.slice(0, -1))
  }

  // A hardware keyboard works too.
  const keyRef = useRef({ press, back, submit })
  useEffect(() => { keyRef.current = { press, back, submit } })
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (/^\d$/.test(event.key)) { event.preventDefault(); keyRef.current.press(event.key) }
      else if (event.key === 'Backspace') { event.preventDefault(); keyRef.current.back() }
      else if (event.key === 'Enter') { event.preventDefault(); void keyRef.current.submit() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const slots = Math.max(MIN, pin.length)
  const status = locked ? `Too many tries. Try again in ${waitSeconds}s.` : message

  return (
    <div className="pin-backdrop" role="presentation">
      <section ref={ref} className="pin-sheet glass-strong" role="dialog" aria-modal="true" aria-labelledby="pin-title">
        <header className="pin-header">
          <span className="pin-icon"><KeyRound size={24} aria-hidden="true" /></span>
          <h2 id="pin-title">{title}</h2>
          {hint && <p>{hint}</p>}
        </header>
        <div key={shakes} className={`pin-dots${shakes ? ' is-wrong' : ''}`} aria-label={`${pin.length} digits entered`} role="img">
          {Array.from({ length: slots }, (_, index) => <i key={index} className={index < pin.length ? 'is-filled' : ''} />)}
        </div>
        <p className={`pin-status${locked || message ? ' is-error' : ''}`} role="status" aria-live="polite">{status ?? (busy ? 'Checking…' : ' ')}</p>
        <div className="pin-keys">
          {KEYS.map((digit) => (
            <button key={digit} type="button" className="pin-key" onClick={() => press(digit)} disabled={locked || busy}>{digit}</button>
          ))}
          <button type="button" className="pin-key is-small" onClick={back} disabled={locked || busy || !pin} aria-label="Delete last digit"><Delete size={26} aria-hidden="true" /></button>
          <button type="button" className="pin-key" onClick={() => press('0')} disabled={locked || busy}>0</button>
          <button type="button" className="pin-key is-small is-go" onClick={() => void submit()} disabled={locked || busy || pin.length < MIN}>OK</button>
        </div>
        <button type="button" className="pin-cancel" data-autofocus onClick={onCancel}>Cancel</button>
      </section>
    </div>
  )
}

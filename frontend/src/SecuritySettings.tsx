import { useCallback, useEffect, useState } from 'react'
import { KeyRound, Lock, ShieldCheck } from 'lucide-react'
import { apiUrl, responseError, timeoutSignal } from './api'
import { PinPad, type PinResult } from './PinPad'
import { pinRefusal } from './pinApi'
import { relock, setUnlockToken } from './panelLock'
import './SecuritySettings.css'

export type PinAreaKey = 'locks' | 'garage' | 'alarm' | 'routines' | 'settings'

export interface PinStatus {
  pinSet: boolean
  areas: Record<PinAreaKey, boolean>
  childLock: boolean
  guest: boolean
  guarded: PinAreaKey[]
  unlocked: boolean
  unlockedFor: number
  lockedOutFor: number
  ttl: number
}

const AREA_LABELS: { key: PinAreaKey; label: string; hint: string }[] = [
  { key: 'locks', label: 'Unlocking doors', hint: 'Locking never needs the PIN' },
  { key: 'garage', label: 'Opening the garage', hint: 'Closing never needs the PIN' },
  { key: 'alarm', label: 'Siren and alarm', hint: '' },
  { key: 'routines', label: 'Routines and Night Mode', hint: 'Scenes, scripts, Night Mode, Secure the house, Run rule now' },
  { key: 'settings', label: 'Changing settings', hint: 'Also rules and holiday-light schedules' },
]

type Flow =
  | { kind: 'set'; step: 'new' | 'confirm'; next?: string }
  | { kind: 'change'; step: 'current' | 'new' | 'confirm'; current?: string; next?: string }
  | { kind: 'remove' }

const TITLES = {
  current: 'Enter your current PIN',
  new: 'Choose a new PIN (4 to 8 digits)',
  confirm: 'Enter the new PIN again',
}

/** Settings > Security: the PIN, what it guards, and the child lock. Saves on its own. */
export function SecuritySettings() {
  const [status, setStatus] = useState<PinStatus | null>(null)
  const [flow, setFlow] = useState<Flow | null>(null)
  const [note, setNote] = useState<{ tone: 'success' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const response = await fetch(apiUrl('pin'), { cache: 'no-store', signal: timeoutSignal(15_000) })
      if (!response.ok) throw await responseError(response, 'Could not load security settings')
      setStatus(await response.json())
    } catch (error) {
      setNote({ tone: 'error', text: error instanceof Error ? error.message : 'Could not load security settings' })
    }
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0)
    return () => window.clearTimeout(timer)
  }, [load])

  async function savePin(pin: string, currentPin?: string): Promise<PinResult> {
    const response = await fetch(apiUrl('pin'), {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pin, ...(currentPin ? { currentPin } : {}) }),
    })
    if (!response.ok) return pinRefusal(response)
    const data = await response.json() as { token: string; expiresIn: number }
    setUnlockToken(data.token, data.expiresIn)
    setFlow(null)
    setNote({ tone: 'success', text: currentPin ? 'PIN changed.' : 'PIN set. Important controls now ask for it.' })
    void load()
    return { ok: true }
  }

  async function removePin(pin: string): Promise<PinResult> {
    const response = await fetch(apiUrl('pin/remove'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pin }) })
    if (!response.ok) return pinRefusal(response)
    setStatus(await response.json())
    relock()
    setFlow(null)
    setNote({ tone: 'success', text: 'PIN removed. Nothing asks for it now.' })
    return { ok: true }
  }

  async function onPin(pin: string): Promise<PinResult> {
    if (!flow) return { ok: true }
    if (flow.kind === 'remove') return removePin(pin)
    if (flow.kind === 'change' && flow.step === 'current') { setFlow({ ...flow, step: 'new', current: pin }); return { ok: true } }
    if (flow.step === 'new') { setFlow({ ...flow, step: 'confirm', next: pin }); return { ok: true } }
    if (pin !== flow.next) {
      setFlow({ ...flow, step: 'new', next: undefined })
      return { ok: false, message: 'The two PINs did not match. Choose a new PIN again.' }
    }
    const result = await savePin(pin, flow.kind === 'change' ? flow.current : undefined)
    // A wrong current PIN only shows up here, at the end: start again from it.
    if (!result.ok && flow.kind === 'change') setFlow({ kind: 'change', step: 'current' })
    return result
  }

  async function saveSettings(change: { areas?: Partial<Record<PinAreaKey, boolean>>; childLock?: boolean }) {
    setBusy(true)
    setNote(null)
    try {
      // Needs the PIN: the app-wide fetch wrapper shows the pad and sends this again once unlocked.
      const response = await fetch(apiUrl('pin/settings'), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(change) })
      if (!response.ok) throw await responseError(response, 'Could not save')
      setStatus(await response.json())
    } catch (error) {
      setNote({ tone: 'error', text: error instanceof Error ? error.message : 'Could not save' })
    } finally {
      setBusy(false)
    }
  }

  const step = flow ? (flow.kind === 'remove' ? 'current' : flow.step) : null

  return (
    <div className="security-settings" role="tabpanel" id="config-panel-security" aria-labelledby="config-tab-security">
      {!status ? <p className="config-hint">{note?.text ?? 'Loading…'}</p> : (
        <>
          <fieldset>
            <legend><KeyRound size={16} aria-hidden="true" /> PIN</legend>
            <p className="config-hint">
              {status.pinSet
                ? 'A PIN is set. After it is entered, important controls stay open for 5 minutes. Tap the open padlock at the top to lock sooner.'
                : 'No PIN yet: anyone at the panel can unlock doors, open the garage and change settings.'}
            </p>
            <div className="security-actions">
              {status.pinSet ? (
                <>
                  <button type="button" className="detail-action" onClick={() => { setNote(null); setFlow({ kind: 'change', step: 'current' }) }}>Change PIN</button>
                  <button type="button" className="detail-action" onClick={() => { setNote(null); setFlow({ kind: 'remove' }) }}>Remove PIN</button>
                </>
              ) : (
                <button type="button" className="detail-action primary" onClick={() => { setNote(null); setFlow({ kind: 'set', step: 'new' }) }}>Set a PIN</button>
              )}
            </div>
          </fieldset>

          <fieldset disabled={!status.pinSet || busy}>
            <legend><ShieldCheck size={16} aria-hidden="true" /> Ask for the PIN for</legend>
            {status.guest && <p className="security-guest">Guest mode is on: everything below asks for the PIN, and so does leaving Guest mode.</p>}
            <div className="security-areas">
              {AREA_LABELS.map(({ key, label, hint }) => (
                <label key={key} className="config-light-check security-check">
                  <input type="checkbox" checked={status.areas[key]} onChange={(event) => void saveSettings({ areas: { [key]: event.target.checked } })} />
                  <span>{label}{hint && <small>{hint}</small>}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset disabled={!status.pinSet || busy}>
            <legend><Lock size={16} aria-hidden="true" /> Child lock</legend>
            <label className="config-light-check security-check">
              <input type="checkbox" checked={status.childLock} onChange={(event) => void saveSettings({ childLock: event.target.checked })} />
              <span>Lock every control<small>The panel still shows everything, but any button asks for the PIN</small></span>
            </label>
            {!status.pinSet && <p className="config-hint">Set a PIN first.</p>}
          </fieldset>
        </>
      )}
      {status && note && <p className={note.tone === 'error' ? 'detail-error' : 'config-success'} role="status">{note.text}</p>}
      {flow && step && (
        <PinPad
          key={flow.kind}
          title={flow.kind === 'remove' ? 'Enter the PIN to remove it' : TITLES[step]}
          lockedForSeconds={step === 'current' || flow.kind === 'remove' ? status?.lockedOutFor : undefined}
          onSubmit={onPin}
          onCancel={() => setFlow(null)}
        />
      )}
    </div>
  )
}

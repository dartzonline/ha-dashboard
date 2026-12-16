import { LockOpen } from 'lucide-react'
import { PinPad } from './PinPad'
import { verifyPin } from './pinApi'
import { AREA_PROMPTS, finishUnlock, relock, usePanelLock } from './panelLock'
import './PinPad.css'

/**
 * Mount once, anywhere in the app. Shows the PIN pad whenever a request needs it (see panelLock.ts)
 * and lets that request go ahead once the PIN is right.
 */
export function PinGate() {
  const { request } = usePanelLock()
  if (!request) return null
  return (
    <PinPad
      key={request.area}
      title={AREA_PROMPTS[request.area] ?? 'Enter the PIN'}
      hint="Unlocks important controls for 5 minutes"
      onSubmit={async (pin) => {
        const result = await verifyPin(pin)
        if (result.ok) finishUnlock(true)
        return result
      }}
      onCancel={() => finishUnlock(false)}
    />
  )
}

/**
 * For the top bar: an open padlock while the panel is unlocked, with the minutes left. Tapping it
 * locks again straight away. Renders nothing while locked.
 */
export function PanelLockButton({ className = 'topbar-chip' }: { className?: string }) {
  const { unlocked, secondsLeft } = usePanelLock()
  if (!unlocked) return null
  const minutes = Math.ceil(secondsLeft / 60)
  const label = `Unlocked for ${minutes} more ${minutes === 1 ? 'minute' : 'minutes'}. Tap to lock now`
  return (
    <button type="button" className={`${className} panel-lock-button`} onClick={() => relock()} title={label} aria-label={label}>
      <LockOpen size={18} aria-hidden="true" />
      <span className="panel-lock-minutes">{minutes}m</span>
    </button>
  )
}

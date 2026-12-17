import { DoorOpen, Lock, Moon } from 'lucide-react'
import './NightClock.css'

interface NightClockProps {
  now: Date
  outside: number | null
  modeLabel: string | null
  /** Doors, windows or locks that need a look, by name. */
  openings: string[]
  onWake: () => void
}

/** A big, dim clock for the small hours: the time, outside, the mode and whether the house is shut. */
export function NightClock({ now, outside, modeLabel, openings, onWake }: NightClockProps) {
  const time = now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M$/i, '')
  return (
    <div className="night-clock" role="button" tabIndex={0} aria-label={`${time}. Tap to wake the panel`} onClick={onWake} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') onWake() }}>
      <p className="night-clock-date">{now.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}</p>
      <p className="night-clock-time reading">{time}</p>
      <p className="night-clock-facts">
        {outside !== null && <span className="reading">{Math.round(outside)}° outside</span>}
        {modeLabel && <span><Moon size={16} aria-hidden="true" />{modeLabel}</span>}
        {openings.length
          ? <span className="is-alert"><DoorOpen size={16} aria-hidden="true" />{openings.slice(0, 2).join(' · ')}{openings.length > 2 ? ` +${openings.length - 2}` : ''}</span>
          : <span><Lock size={16} aria-hidden="true" />All shut</span>}
      </p>
    </div>
  )
}

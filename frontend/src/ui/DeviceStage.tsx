import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ImagePlus } from 'lucide-react'
import { apiUrl, responseError, timeoutSignal } from '../api'
import './DeviceStage.css'

/** What the light behind a device's picture says. `off` is no light at all. */
export type StageLight = 'good' | 'warn' | 'danger' | 'heat' | 'cool' | 'lamp' | 'off'
interface Picture { version: number; cutout: boolean; width: number; height: number }
type Listing = Record<string, Picture | null>

interface DeviceStageProps {
  /** The picture's name on the server (see backend/app/pictures.py). */
  slot: string
  alt: string
  light: StageLight
  /** Light that breathes, for something under way such as charging. */
  active?: boolean
  /** The device cannot be reached: the picture is dimmed, so old readings do not look live. */
  asleep?: boolean
  /** Shown until the household adds a picture. */
  placeholder: ReactNode
  /** The placeholder is artwork in its own right (ui/DeviceArt), not a faint icon asking for a picture. */
  drawn?: boolean
  /** `column` puts the picture above its readings, for a narrow pane beside a grid. */
  layout?: 'wide' | 'column'
  children: ReactNode
}

/** A device's own picture, lit by what it is doing, with its readings beside it. */
export function DeviceStage({ slot, alt, light, active = false, asleep = false, placeholder, drawn = false, layout = 'wide', children }: DeviceStageProps) {
  const [picture, setPicture] = useState<Picture | null | undefined>(undefined)
  const [message, setMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    let stopped = false
    fetch(apiUrl('pictures'), { signal: timeoutSignal(15_000) })
      .then((response) => response.ok ? response.json() as Promise<Listing> : {} as Listing)
      .then((listing) => { if (!stopped) setPicture(listing[slot] ?? null) })
      .catch(() => { if (!stopped) setPicture(null) })
    return () => { stopped = true }
  }, [slot])

  async function choose(file: File | undefined) {
    if (!file) return
    setBusy(true)
    setMessage(null)
    try {
      const body = new FormData()
      body.append('file', file)
      const response = await fetch(apiUrl(`pictures/${slot}`), { method: 'POST', body, signal: timeoutSignal(60_000) })
      if (!response.ok) throw await responseError(response, 'Could not save the picture')
      setPicture((await response.json() as Listing)[slot] ?? null)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not save the picture')
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  return (
    <section className={`device-stage glass light-${light}${active ? ' is-active' : ''}${asleep ? ' is-asleep' : ''}${layout === 'column' ? ' is-column' : ''}${picture && !picture.cutout ? ' is-photo' : ''}`} aria-label={alt}>
      <div className="device-stage-scene">
        <span className="device-stage-light" aria-hidden="true" />
        {picture
          ? <img src={apiUrl(`pictures/${slot}?v=${picture.version}`)} width={picture.width} height={picture.height} alt={alt} draggable={false} />
          : picture === null && <span className={`device-stage-placeholder${drawn ? ' is-drawn' : ''}`} aria-hidden="true">{placeholder}</span>}
      </div>
      <div className="device-stage-copy">{children}</div>
      {picture !== undefined && (
        <button type="button" className={`device-stage-add${picture || drawn ? ' is-quiet' : ''}`} disabled={busy} onClick={() => input.current?.click()} aria-label={picture ? 'Change the picture' : drawn ? 'Add a picture' : undefined}>
          <ImagePlus size={18} aria-hidden="true" />{!picture && !drawn && <span>{busy ? 'Saving…' : 'Add a picture'}</span>}
        </button>
      )}
      <input ref={input} type="file" accept="image/png,image/webp,image/jpeg" hidden onChange={(event) => void choose(event.target.files?.[0])} />
      {message && <p className="device-stage-message" role="alert">{message}</p>}
    </section>
  )
}

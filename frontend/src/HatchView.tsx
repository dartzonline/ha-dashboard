import { useEffect, useState } from 'react'
import { Baby, Clock, Pause, Play, Volume2 } from 'lucide-react'
import { apiUrl, responseError, timeoutSignal } from './api'
import type { HAEntity } from './types'
import { EmptyState, InlineError } from './ui/StateMessages'
import { PageFrame } from './ui/PageFrame'
import { HatchArt } from './ui/DeviceArt'
import './HatchView.css'

interface HatchViewProps {
  entities: Map<string, HAEntity>
  onService: (domain: string, service: string, data: Record<string, unknown>) => Promise<unknown>
}

export interface HatchSchedule {
  enabled: boolean
  nightLight: boolean
  brightness: number
  nightStart: string
  nightEnd: string
  dayStart: string
  dayEnd: string
  blinkSeconds: number
}

const COLOURS = [
  { name: 'Red', rgbw: [255, 0, 0, 0], css: '#ff3b30' },
  { name: 'Amber', rgbw: [255, 110, 0, 0], css: '#ff9500' },
  { name: 'Warm white', rgbw: [0, 0, 0, 255], css: '#ffe3b0' },
  { name: 'Blue', rgbw: [0, 60, 255, 0], css: '#3b82f6' },
  { name: 'Green', rgbw: [0, 255, 60, 0], css: '#34c759' },
]

const TIMES = [
  { key: 'nightStart', label: 'Night from' },
  { key: 'nightEnd', label: 'Night until' },
  { key: 'dayStart', label: 'Day from' },
  { key: 'dayEnd', label: 'Day until' },
] as const

function useHatchSchedule() {
  const [schedule, setSchedule] = useState<HatchSchedule | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let stopped = false
    fetch(apiUrl('config'), { signal: timeoutSignal(15_000) })
      .then(async (response) => {
        if (!response.ok) throw await responseError(response, 'Could not load the schedule')
        const data: { hatchSchedule?: HatchSchedule } = await response.json()
        if (!stopped) setSchedule(data.hatchSchedule ?? null)
      })
      .catch((loadError: Error) => { if (!stopped) setError(loadError.message) })
    return () => { stopped = true }
  }, [])

  async function save(change: Partial<HatchSchedule>) {
    if (!schedule) return
    const next = { ...schedule, ...change }
    setSchedule(next)
    try {
      const response = await fetch(apiUrl('config'), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hatchSchedule: next }),
      })
      if (!response.ok) throw await responseError(response, 'Could not save the schedule')
      setError(null)
    } catch (saveError) {
      setSchedule(schedule)
      setError(saveError instanceof Error ? saveError.message : 'Could not save the schedule')
    }
  }

  return { schedule, save, error }
}

export function HatchView({ entities, onService }: HatchViewProps) {
  const { schedule, save, error } = useHatchSchedule()
  const [failure, setFailure] = useState<string | null>(null)
  const lightId = Array.from(entities.keys()).find((id) => /^light\.\w*hatch\w*_night_light$/.test(id))

  if (!lightId) {
    return <PageFrame title="Hatch" icon={<Baby />}><div className="hatch-absent"><span className="art-inline"><HatchArt glow={null} /></span><EmptyState title="No Hatch found in Home Assistant" hint="It appears here by itself once Home Assistant has it again." /></div></PageFrame>
  }

  const base = lightId.slice('light.'.length, -'_night_light'.length)
  const light = entities.get(lightId)
  const clockId = `light.${base}_clock_display`
  const clock = entities.get(clockId)
  const speakerId = `media_player.${base}_speaker`
  const speaker = entities.get(speakerId)
  const soundId = `select.${base}_stock_sound`
  const sound = entities.get(soundId)
  const lit = light?.state === 'on'
  const rgb = light?.attributes.rgb_color as number[] | null | undefined
  // The white channel alone reports no colour; it is a warm white.
  const glow = lit ? (rgb ? `rgb(${rgb.join(',')})` : '#ffe3b0') : null
  const percent = lit ? Math.round((Number(light?.attributes.brightness ?? 0) / 255) * 100) : 0
  const volume = Math.round(Number(speaker?.attributes.volume_level ?? 0) * 100)
  const playing = speaker?.state === 'playing'
  const sounds = Array.isArray(sound?.attributes.options) ? (sound.attributes.options as string[]) : []

  function call(domain: string, service: string, data: Record<string, unknown>) {
    setFailure(null)
    onService(domain, service, data).catch((callError: Error) => setFailure(callError.message))
  }

  return (
    <PageFrame
      className="hatch-view"
      title="Hatch"
      icon={<Baby />}
      meta={light?.state === 'unavailable' ? 'Offline' : lit ? `Light on · ${percent}%` : 'Light off'}
    >
      {(failure || error) && <InlineError message={failure ?? error ?? ''} />}
      <div className="hatch-grid" data-swipe-ignore>
        <section className="hatch-card glass" aria-label="Night light">
          <button
            type="button"
            className={`hatch-orb${lit ? ' is-on' : ''}`}
            style={glow ? { ['--hatch-glow' as string]: glow } : undefined}
            aria-pressed={lit}
            aria-label={lit ? 'Turn night light off' : 'Turn night light on'}
            onClick={() => call('light', lit ? 'turn_off' : 'turn_on', { entity_id: lightId })}
          >
            <HatchArt glow={glow} />
          </button>
          <p className="hatch-says">{light?.state === 'unavailable' ? 'Not reporting' : lit ? `Light on · ${percent}%` : 'Light off · tap to turn on'}</p>
          <div className="hatch-row">
            {COLOURS.map((colour) => (
              <button key={colour.name} type="button" className="hatch-swatch" style={{ background: colour.css }} aria-label={colour.name} title={colour.name} onClick={() => call('light', 'turn_on', { entity_id: lightId, rgbw_color: colour.rgbw })} />
            ))}
          </div>
          <div className="hatch-row">
            {[5, 20, 50, 100].map((level) => (
              <button key={level} type="button" className="hatch-button" onClick={() => call('light', 'turn_on', { entity_id: lightId, brightness_pct: level })}>{level}%</button>
            ))}
          </div>
        </section>

        <section className="hatch-card glass" aria-label="Sounds and clock">
          <h3><Volume2 size={18} aria-hidden="true" /> Sounds</h3>
          <div className="hatch-sounds">
            {sounds.filter((name) => name !== 'None').map((name) => (
              <button key={name} type="button" className="hatch-button" aria-pressed={playing && sound?.state === name} onClick={() => call('select', 'select_option', { entity_id: soundId, option: name })}>{name}</button>
            ))}
          </div>
          <div className="hatch-row">
            <button type="button" className="hatch-button" aria-label={playing ? 'Pause' : 'Play'} onClick={() => call('media_player', playing ? 'media_pause' : 'media_play', { entity_id: speakerId })}>{playing ? <Pause size={18} /> : <Play size={18} />}</button>
            <button type="button" className="hatch-button" onClick={() => call('media_player', 'volume_down', { entity_id: speakerId })}>Quieter</button>
            <span>{volume}%</span>
            <button type="button" className="hatch-button" onClick={() => call('media_player', 'volume_up', { entity_id: speakerId })}>Louder</button>
          </div>
          <button type="button" className="hatch-button" aria-pressed={clock?.state === 'on'} onClick={() => call('light', clock?.state === 'on' ? 'turn_off' : 'turn_on', { entity_id: clockId })}>
            <Clock size={18} aria-hidden="true" /> Clock {clock?.state === 'on' ? 'on' : 'off'}
          </button>
        </section>

        {schedule && (
          <section className="hatch-card glass" aria-label="Schedule">
            <h3><Clock size={18} aria-hidden="true" /> Schedule</h3>
            <button type="button" className="hatch-button" aria-pressed={schedule.enabled} onClick={() => void save({ enabled: !schedule.enabled })}>Schedule {schedule.enabled ? 'on' : 'off'}</button>
            <button type="button" className="hatch-button" aria-pressed={schedule.nightLight} onClick={() => void save({ nightLight: !schedule.nightLight })}>Red all night: {schedule.nightLight ? 'yes' : 'no'}</button>
            <div className="hatch-times">
              {TIMES.map(({ key, label }) => (
                <label key={key}>{label}<input type="time" value={schedule[key]} onChange={(event) => { if (event.target.value) void save({ [key]: event.target.value }) }} /></label>
              ))}
            </div>
            <p>In both windows the clock shows for {schedule.blinkSeconds} seconds of every minute; outside them it stays off.</p>
          </section>
        )}
      </div>
    </PageFrame>
  )
}

import { useState } from 'react'
import { X } from 'lucide-react'
import { MODE_INFO } from './modeInfo'
import { friendlyName } from './entityNames'
import type { HAEntity } from './types'
import type { HomeModeId, HomeModeSettings, HomeModeState } from './useHomeMode'
import './ModeSheet.css'

const ACTION_LABELS: Record<string, string> = {
  lockDoors: 'Lock the doors',
  lightsOff: 'Switch lights off',
  nightRoutine: 'Run the Night routine (locks, garage, indoor lights)',
  simulateLights: 'Switch lights on and off in the evening',
}

const PHONE_HINT = /iphone|phone|pixel|galaxy|android|watch/i

interface ModeSheetProps {
  state: HomeModeState
  entities: Map<string, HAEntity>
  onSetMode: (mode: HomeModeId) => Promise<void>
  onSave: (settings: HomeModeSettings) => Promise<void>
  onClose: () => void
}

function since(seconds: number) {
  const minutes = Math.max(0, Math.round((Date.now() / 1000 - seconds) / 60))
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  return hours < 48 ? `${hours} h` : `${Math.floor(hours / 24)} days`
}

/** Pick a mode, and say how modes switch on their own and what each one does. */
export function ModeSheet({ state, entities, onSetMode, onSave, onClose }: ModeSheetProps) {
  const [draft, setDraft] = useState<HomeModeSettings>(state.settings)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [phoneEntry, setPhoneEntry] = useState('')

  const all = Array.from(entities.values())
  const phones = all.filter((entity) => entity.entity_id.startsWith('device_tracker.') && (PHONE_HINT.test(entity.entity_id) || PHONE_HINT.test(friendlyName(entity)) || draft.phones.includes(entity.entity_id)))
  const temperatures = all.filter((entity) => entity.entity_id.startsWith('sensor.') && entity.attributes.device_class === 'temperature')
  const lights = all.filter((entity) => entity.entity_id.startsWith('light.') && !Array.isArray(entity.attributes.entity_id))

  async function run(task: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await task()
    } catch (taskError) {
      setError(taskError instanceof Error ? taskError.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  function toggleIn(list: string[], id: string) {
    return list.includes(id) ? list.filter((item) => item !== id) : [...list, id]
  }

  return (
    <div className="mode-backdrop" onClick={onClose}>
      <section className="mode-sheet glass-strong" role="dialog" aria-modal="true" aria-label="Home mode" onClick={(event) => event.stopPropagation()} data-swipe-ignore>
        <header>
          <h2>Home mode</h2>
          <button type="button" className="mode-close" onClick={onClose} aria-label="Close"><X /></button>
        </header>
        <p className="mode-now">{MODE_INFO[state.mode].label} for {since(state.since)}{state.manual ? ' · picked by hand' : ' · automatic'}</p>
        {state.pet && (
          <p className={`mode-pet is-${state.pet.status}`}>
            Dog in the den: {state.pet.temperature === null ? 'temperature unknown' : `${Math.round(state.pet.temperature)}${state.pet.unit}`}
            {state.pet.status === 'cold' ? ' · too cold' : state.pet.status === 'hot' ? ' · too warm' : ''}
            {state.pet.watching ? ' · watched while you are out' : ''}
          </p>
        )}
        <div className="mode-grid">
          {(Object.keys(MODE_INFO) as HomeModeId[]).map((mode) => (
            <button key={mode} type="button" className="mode-choice" aria-pressed={state.mode === mode} disabled={busy} onClick={() => void run(() => onSetMode(mode))}>
              {MODE_INFO[mode].icon}
              <strong>{MODE_INFO[mode].label}</strong>
              <span>{MODE_INFO[mode].hint}</span>
            </button>
          ))}
        </div>
        {error && <p className="mode-error" role="alert">{error}</p>}
        <button type="button" className="mode-link" onClick={() => setShowSettings((open) => !open)}>{showSettings ? 'Hide settings' : 'Settings'}</button>
        {showSettings && (
          <div className="mode-settings">
            <label className="mode-check"><input type="checkbox" checked={draft.auto} onChange={(event) => setDraft({ ...draft, auto: event.target.checked })} /> Switch Home, Away and Night automatically</label>
            <div className="mode-times">
              <label>Night from<input type="time" value={draft.nightStart} onChange={(event) => event.target.value && setDraft({ ...draft, nightStart: event.target.value })} /></label>
              <label>Night until<input type="time" value={draft.nightEnd} onChange={(event) => event.target.value && setDraft({ ...draft, nightEnd: event.target.value })} /></label>
              <label>Away after (min)<input type="number" min={1} max={240} value={draft.awayAfterMinutes} onChange={(event) => setDraft({ ...draft, awayAfterMinutes: Math.min(240, Math.max(1, Number(event.target.value) || 15)) })} /></label>
            </div>
            <h3>Household phones</h3>
            <p className="mode-hint">Away starts when every phone here has been off the Wi-Fi for the minutes above and nothing has moved indoors for 15 minutes. With none, Away is only set by hand. A phone can also be followed by its MAC address or its name as the Orbi shows it, which keeps working when Home Assistant makes a new tracker for it.</p>
            {draft.phones.filter((entry) => !entry.startsWith('device_tracker.')).map((entry) => (
              <label key={entry} className="mode-check"><input type="checkbox" checked onChange={() => setDraft({ ...draft, phones: draft.phones.filter((item) => item !== entry) })} /> {entry.startsWith('mac:') ? `MAC ${entry.slice(4)}` : `Named “${entry.slice(5)}”`}</label>
            ))}
            <form className="mode-add" onSubmit={(event) => {
              event.preventDefault()
              const value = phoneEntry.trim()
              if (!value) return
              const entry = /^([0-9a-f]{2}[:-]){5}[0-9a-f]{2}$/i.test(value) ? `mac:${value.toLowerCase().replaceAll('-', ':')}` : `name:${value}`
              if (!draft.phones.includes(entry)) setDraft({ ...draft, phones: [...draft.phones, entry] })
              setPhoneEntry('')
            }}>
              <input value={phoneEntry} maxLength={40} placeholder="MAC address or phone name, e.g. Swetcha" onChange={(event) => setPhoneEntry(event.target.value)} />
              <button type="submit">Add phone</button>
            </form>
            <div className="mode-list">
              {phones.map((entity) => (
                <label key={entity.entity_id} className="mode-check"><input type="checkbox" checked={draft.phones.includes(entity.entity_id)} onChange={() => setDraft({ ...draft, phones: toggleIn(draft.phones, entity.entity_id) })} /> {friendlyName(entity)} <small>{entity.state === 'home' ? 'home' : 'away'}{typeof entity.attributes.mac === 'string' ? ` · ${entity.attributes.mac}` : ''}{typeof entity.attributes.ip === 'string' ? ` · ${entity.attributes.ip}` : ''}</small></label>
              ))}
            </div>
            <h3>What each mode does</h3>
            {(['away', 'night', 'vacation'] as HomeModeId[]).map((mode) => (
              <div key={mode} className="mode-actions">
                <strong>{MODE_INFO[mode].label}</strong>
                {Object.keys(draft.actions[mode] ?? {}).map((key) => (
                  <label key={key} className="mode-check"><input type="checkbox" checked={draft.actions[mode][key]} onChange={(event) => setDraft({ ...draft, actions: { ...draft.actions, [mode]: { ...draft.actions[mode], [key]: event.target.checked } } })} /> {ACTION_LABELS[key] ?? key}</label>
                ))}
              </div>
            ))}
            <h3>Dog in the den</h3>
            <p className="mode-hint">While Away (not on Vacation, when the dog is at the sitter's), phones are told if the den stays outside this range for 10 minutes, or if its sensor stops reporting. Modes never change the thermostat.</p>
            <label className="mode-check"><input type="checkbox" checked={draft.petCare.enabled} onChange={(event) => setDraft({ ...draft, petCare: { ...draft.petCare, enabled: event.target.checked } })} /> Watch the den's temperature</label>
            <div className="mode-times">
              <label>Sensor<select value={draft.petCare.sensor} onChange={(event) => setDraft({ ...draft, petCare: { ...draft.petCare, sensor: event.target.value } })}>
                {temperatures.map((entity) => <option key={entity.entity_id} value={entity.entity_id}>{friendlyName(entity)}</option>)}
              </select></label>
              <label>Too cold below<input type="number" min={30} max={100} value={draft.petCare.low} onChange={(event) => setDraft({ ...draft, petCare: { ...draft.petCare, low: Number(event.target.value) || 62 } })} /></label>
              <label>Too warm above<input type="number" min={30} max={110} value={draft.petCare.high} onChange={(event) => setDraft({ ...draft, petCare: { ...draft.petCare, high: Number(event.target.value) || 80 } })} /></label>
            </div>
            <h3>Vacation lights</h3>
            <div className="mode-list">
              {lights.map((entity) => (
                <label key={entity.entity_id} className="mode-check"><input type="checkbox" checked={draft.vacationLights.includes(entity.entity_id)} onChange={() => setDraft({ ...draft, vacationLights: toggleIn(draft.vacationLights, entity.entity_id) })} /> {friendlyName(entity)}</label>
              ))}
            </div>
            <button type="button" className="mode-save" disabled={busy} onClick={() => void run(() => onSave(draft))}>Save settings</button>
          </div>
        )}
      </section>
    </div>
  )
}

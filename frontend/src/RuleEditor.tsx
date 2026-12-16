import { useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { Minus, Plus, Trash2, X } from 'lucide-react'
import { friendlyName } from './entityNames'
import {
  MODE_LABELS, WEEKDAYS, actionWords, conditionWords, ruleSentence, servicesFor, stateChoices,
  type Entities, type RuleAction, type RuleCondition, type RuleDraft, type RuleMode, type RuleTrigger,
} from './ruleSentence'

const MODES = Object.keys(MODE_LABELS) as RuleMode[]
const TRIGGER_DOMAINS = ['binary_sensor', 'cover', 'lock', 'light', 'switch', 'fan', 'media_player', 'input_boolean', 'device_tracker']
const ACTION_DOMAINS = ['light', 'switch', 'fan', 'media_player', 'cover', 'lock', 'input_boolean']

/** Buttons for a small set of choices; the chosen one is pressed. */
function Choice<T extends string | number>({ options, value, onChange, label }: { options: { value: T; label: string }[]; value: T | T[]; onChange: (value: T) => void; label: string }) {
  const chosen = Array.isArray(value) ? value : [value]
  return (
    <div className="rule-choice" role="group" aria-label={label}>
      {options.map((option) => (
        <button key={String(option.value)} type="button" aria-pressed={chosen.includes(option.value)} onClick={() => onChange(option.value)}>{option.label}</button>
      ))}
    </div>
  )
}

function Stepper({ value, onChange, min, max, step, words, label }: { value: number; onChange: (value: number) => void; min: number; max: number; step: number; words: (value: number) => string; label: string }) {
  const clamp = (next: number) => Math.min(max, Math.max(min, next))
  return (
    <div className="rule-stepper" role="group" aria-label={label}>
      <button type="button" aria-label={`Less ${label.toLowerCase()}`} disabled={value <= min} onClick={() => onChange(clamp(value - step))}><Minus aria-hidden="true" /></button>
      <span>{words(value)}</span>
      <button type="button" aria-label={`More ${label.toLowerCase()}`} disabled={value >= max} onClick={() => onChange(clamp(value + step))}><Plus aria-hidden="true" /></button>
    </div>
  )
}

/** A searchable list of devices of the given kinds. */
export function EntityList({ entities, domains, selected, onPick, label }: { entities: Entities; domains: string[]; selected: string[]; onPick: (entityId: string) => void; label: string }) {
  const [query, setQuery] = useState('')
  const options = useMemo(() => {
    const words = query.trim().toLowerCase()
    return [...entities.values()]
      .filter((entity) => domains.includes(entity.entity_id.split('.')[0]))
      .map((entity) => ({ id: entity.entity_id, name: friendlyName(entity), state: entity.state }))
      .filter((item) => !words || `${item.name} ${item.id}`.toLowerCase().includes(words))
      .sort((a, b) => Number(selected.includes(b.id)) - Number(selected.includes(a.id)) || a.name.localeCompare(b.name))
  }, [entities, domains, query, selected])
  return (
    <div className="rule-entities">
      <input type="search" placeholder="Find a device" aria-label={`Find ${label}`} value={query} onChange={(event) => setQuery(event.target.value)} />
      <div className="rule-entity-list" role="listbox" aria-label={label} aria-multiselectable={selected.length > 1}>
        {options.length === 0 && <p className="rule-hint">No devices match.</p>}
        {options.slice(0, 80).map((item) => (
          <button key={item.id} type="button" role="option" aria-selected={selected.includes(item.id)} onClick={() => onPick(item.id)}>
            <strong>{item.name}</strong>
            <small>{item.state === 'unavailable' ? 'Offline' : item.state.replaceAll('_', ' ')}</small>
          </button>
        ))}
      </div>
    </div>
  )
}

function minutes(value: number) {
  return value === 0 ? 'Right away' : `${value} min`
}

function TriggerEditor({ trigger, onChange, entities }: { trigger: RuleTrigger; onChange: (trigger: RuleTrigger) => void; entities: Entities }) {
  const kinds = [
    { value: 'state', label: 'A device' },
    { value: 'time', label: 'A time' },
    { value: 'sun', label: 'Sun' },
    { value: 'mode', label: 'Home mode' },
    { value: 'presence', label: 'Coming & going' },
  ] as const
  function pick(kind: RuleTrigger['type']) {
    if (kind === trigger.type) return
    if (kind === 'state') onChange({ type: 'state', entityId: '', to: 'off', forMinutes: 0 })
    if (kind === 'time') onChange({ type: 'time', at: '21:00', weekdays: [] })
    if (kind === 'sun') onChange({ type: 'sun', event: 'sunset', offsetMinutes: 0 })
    if (kind === 'mode') onChange({ type: 'mode', mode: 'night' })
    if (kind === 'presence') onChange({ type: 'presence', event: 'first_home' })
  }
  return (
    <>
      <Choice label="What starts it" options={[...kinds]} value={trigger.type} onChange={pick} />
      {trigger.type === 'state' && (
        <>
          {trigger.entityId && (
            <Choice label="State" options={stateChoices(trigger.entityId, entities.get(trigger.entityId))} value={trigger.to} onChange={(to) => onChange({ ...trigger, to })} />
          )}
          {trigger.entityId && (
            <label className="rule-field">For at least
              <Stepper label="Minutes" value={trigger.forMinutes} min={0} max={240} step={trigger.forMinutes >= 15 ? 5 : 1} words={minutes} onChange={(forMinutes) => onChange({ ...trigger, forMinutes })} />
            </label>
          )}
          <EntityList label="Device to watch" entities={entities} domains={TRIGGER_DOMAINS} selected={trigger.entityId ? [trigger.entityId] : []} onPick={(entityId) => {
            const first = stateChoices(entityId, entities.get(entityId))
            onChange({ ...trigger, entityId, to: first.some((choice) => choice.value === trigger.to) ? trigger.to : first[first.length - 1].value })
          }} />
        </>
      )}
      {trigger.type === 'time' && (
        <>
          <label className="rule-field">At <input type="time" value={trigger.at} onChange={(event) => event.target.value && onChange({ ...trigger, at: event.target.value })} /></label>
          <Choice label="Days" options={WEEKDAYS.map((day, index) => ({ value: index, label: day }))} value={trigger.weekdays} onChange={(day) => onChange({ ...trigger, weekdays: trigger.weekdays.includes(day) ? trigger.weekdays.filter((item) => item !== day) : [...trigger.weekdays, day].sort() })} />
          <p className="rule-hint">No days picked means every day.</p>
        </>
      )}
      {trigger.type === 'sun' && (
        <>
          <Choice label="Sun" options={[{ value: 'sunset', label: 'Sunset' }, { value: 'sunrise', label: 'Sunrise' }]} value={trigger.event} onChange={(event) => onChange({ ...trigger, event })} />
          <Stepper label="Offset" value={trigger.offsetMinutes} min={-240} max={240} step={5} onChange={(offsetMinutes) => onChange({ ...trigger, offsetMinutes })}
            words={(value) => value === 0 ? `At ${trigger.event}` : `${Math.abs(value)} min ${value < 0 ? 'before' : 'after'}`} />
        </>
      )}
      {trigger.type === 'mode' && (
        <Choice label="Mode" options={MODES.map((mode) => ({ value: mode, label: MODE_LABELS[mode] }))} value={trigger.mode} onChange={(mode) => onChange({ ...trigger, mode })} />
      )}
      {trigger.type === 'presence' && (
        <>
          <Choice label="Who" options={[{ value: 'first_home', label: 'First person home' }, { value: 'everyone_left', label: 'Everyone leaves' }]} value={trigger.event} onChange={(event) => onChange({ ...trigger, event })} />
          <p className="rule-hint">Uses the household phones picked in the home mode settings.</p>
        </>
      )}
    </>
  )
}

function ConditionEditor({ condition, onChange, entities }: { condition: RuleCondition; onChange: (condition: RuleCondition) => void; entities: Entities }) {
  switch (condition.type) {
    case 'mode':
      return <Choice label="Modes" options={MODES.map((mode) => ({ value: mode, label: MODE_LABELS[mode] }))} value={condition.modes}
        onChange={(mode) => {
          const modes = condition.modes.includes(mode) ? condition.modes.filter((item) => item !== mode) : [...condition.modes, mode]
          if (modes.length) onChange({ ...condition, modes })
        }} />
    case 'time':
      return (
        <div className="rule-times">
          <label className="rule-field">From <input type="time" value={condition.after} onChange={(event) => event.target.value && onChange({ ...condition, after: event.target.value })} /></label>
          <label className="rule-field">Until <input type="time" value={condition.before} onChange={(event) => event.target.value && onChange({ ...condition, before: event.target.value })} /></label>
        </div>
      )
    case 'sun':
      return <Choice label="Sun" options={[{ value: 'down', label: 'Dark' }, { value: 'up', label: 'Light out' }]} value={condition.sun} onChange={(sun) => onChange({ ...condition, sun })} />
    case 'open':
      return <p className="rule-hint">Checks the locks, door sensors and garage.</p>
    case 'state':
      return (
        <>
          {condition.entityId && <Choice label="State" options={stateChoices(condition.entityId, entities.get(condition.entityId))} value={condition.state} onChange={(state) => onChange({ ...condition, state })} />}
          <EntityList label="Device" entities={entities} domains={TRIGGER_DOMAINS} selected={condition.entityId ? [condition.entityId] : []}
            onPick={(entityId) => onChange({ ...condition, entityId, state: stateChoices(entityId, entities.get(entityId))[0].value })} />
        </>
      )
  }
}

function ActionEditor({ action, onChange, entities }: { action: RuleAction; onChange: (action: RuleAction) => void; entities: Entities }) {
  switch (action.type) {
    case 'service': {
      const options = action.entityId ? servicesFor(action.entityId, entities.get(action.entityId)) : []
      return (
        <>
          {options.length > 0 && <Choice label="What to do" options={options.map((option) => ({ value: option.service, label: option.label }))} value={action.service} onChange={(service) => onChange({ ...action, service })} />}
          <EntityList label="Device" entities={entities} domains={ACTION_DOMAINS} selected={action.entityId ? [action.entityId] : []} onPick={(entityId) => {
            const choices = servicesFor(entityId, entities.get(entityId))
            onChange({ ...action, entityId, service: choices.some((option) => option.service === action.service) ? action.service : choices[0]?.service ?? '' })
          }} />
        </>
      )
    }
    case 'wait':
      return <Stepper label="Minutes" value={action.minutes} min={1} max={720} step={action.minutes >= 15 ? 5 : 1} words={(value) => `${value} min`} onChange={(value) => onChange({ ...action, minutes: value })} />
    case 'mode':
      return <Choice label="Mode" options={MODES.map((mode) => ({ value: mode, label: MODE_LABELS[mode] }))} value={action.mode} onChange={(mode) => onChange({ ...action, mode })} />
    case 'notify':
      return (
        <>
          <input className="rule-text" type="text" maxLength={200} placeholder="Message for the phones" aria-label="Phone alert message" value={action.message} onChange={(event) => onChange({ ...action, message: event.target.value })} />
          <label className="rule-check"><input type="checkbox" checked={Boolean(action.listOpen)} onChange={(event) => onChange({ ...action, listOpen: event.target.checked })} /> Add what is unlocked or open</label>
        </>
      )
    case 'panel':
      return <input className="rule-text" type="text" maxLength={200} placeholder="Message for the panel" aria-label="Panel message" value={action.message} onChange={(event) => onChange({ ...action, message: event.target.value })} />
  }
}

const NEW_CONDITIONS: { label: string; make: () => RuleCondition }[] = [
  { label: 'Home mode', make: () => ({ type: 'mode', modes: ['home'] }) },
  { label: 'Time of day', make: () => ({ type: 'time', after: '21:00', before: '06:00' }) },
  { label: 'Dark or light', make: () => ({ type: 'sun', sun: 'down' }) },
  { label: 'A device', make: () => ({ type: 'state', entityId: '', state: 'on' }) },
  { label: 'Door unlocked or open', make: () => ({ type: 'open' }) },
]

const NEW_ACTIONS: { label: string; make: () => RuleAction }[] = [
  { label: 'A device', make: () => ({ type: 'service', entityId: '', service: 'turn_off' }) },
  { label: 'Wait', make: () => ({ type: 'wait', minutes: 5 }) },
  { label: 'Phone alert', make: () => ({ type: 'notify', message: '' }) },
  { label: 'Panel message', make: () => ({ type: 'panel', message: '' }) },
  { label: 'Home mode', make: () => ({ type: 'mode', mode: 'night' }) },
]

function capital(text: string) {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function conditionTitle(condition: RuleCondition, entities: Entities) {
  return condition.type === 'state' && !condition.entityId ? 'Pick a device' : capital(conditionWords(condition, entities))
}

function actionTitle(action: RuleAction, entities: Entities) {
  if (action.type === 'service' && !action.entityId) return 'Pick a device'
  if ((action.type === 'notify' || action.type === 'panel') && !action.message.trim()) return action.type === 'notify' ? 'Phone alert' : 'Panel message'
  return capital(actionWords(action, entities))
}

interface RuleEditorProps {
  initial: RuleDraft
  isNew: boolean
  entities: Entities
  onSave: (draft: RuleDraft) => Promise<unknown>
  onDelete?: () => Promise<unknown>
  onRunNow?: () => Promise<unknown>
  onClose: () => void
}

/** The rule editor: what starts it, only if, then do; with the sentence read back at the top. */
export function RuleEditor({ initial, isNew, entities, onSave, onDelete, onRunNow, onClose }: RuleEditorProps) {
  const [draft, setDraft] = useState<RuleDraft>(initial)
  const [conditionOpen, setConditionOpen] = useState<number | null>(null)
  const [actionOpen, setActionOpen] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const sentence = ruleSentence(draft, entities)

  async function act(work: () => Promise<unknown>, done?: string) {
    setBusy(true)
    setError(null)
    setNote(null)
    try {
      await work()
      if (done) setNote(done)
      return true
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not work')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    const name = draft.name.trim() || sentence.slice(0, 60)
    if (await act(() => onSave({ ...draft, name }))) onClose()
  }

  function setCondition(index: number, condition: RuleCondition) {
    setDraft({ ...draft, conditions: draft.conditions.map((item, at) => at === index ? condition : item) })
  }

  function setAction(index: number, action: RuleAction) {
    setDraft({ ...draft, actions: draft.actions.map((item, at) => at === index ? action : item) })
  }

  return createPortal(
    <div className="rule-editor-backdrop" role="dialog" aria-modal="true" aria-label={isNew ? 'New rule' : 'Edit rule'} data-swipe-ignore>
      <div className="rule-editor glass-strong">
        <header className="rule-editor-head">
          <input className="rule-name" type="text" maxLength={60} placeholder="Name this rule" aria-label="Rule name" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} />
          <button type="button" className="rule-icon-button" aria-label="Close without saving" onClick={onClose}><X aria-hidden="true" /></button>
        </header>
        <p className="rule-sentence-preview">{sentence}</p>
        <div className="rule-editor-columns">
          <section className="rule-step" aria-label="When">
            <h3><span>1</span> When</h3>
            <div className="rule-step-body">
              <TriggerEditor trigger={draft.trigger} entities={entities} onChange={(trigger) => setDraft({ ...draft, trigger })} />
            </div>
          </section>
          <section className="rule-step" aria-label="Only if">
            <h3><span>2</span> Only if <small>optional</small></h3>
            <div className="rule-step-body">
              {draft.conditions.map((condition, index) => (
                <div key={index} className={`rule-item${conditionOpen === index ? ' is-open' : ''}`}>
                  <div className="rule-item-head">
                    <button type="button" className="rule-item-title" aria-expanded={conditionOpen === index} onClick={() => setConditionOpen(conditionOpen === index ? null : index)}>{conditionTitle(condition, entities)}</button>
                    <button type="button" className="rule-icon-button" aria-label="Remove this condition" onClick={() => { setConditionOpen(null); setDraft({ ...draft, conditions: draft.conditions.filter((_, at) => at !== index) }) }}><Trash2 aria-hidden="true" /></button>
                  </div>
                  {conditionOpen === index && <ConditionEditor condition={condition} entities={entities} onChange={(next) => setCondition(index, next)} />}
                </div>
              ))}
              {draft.conditions.length < 6 && (
                <div className="rule-add" role="group" aria-label="Add a condition">
                  {NEW_CONDITIONS.map((item) => (
                    <button key={item.label} type="button" onClick={() => { setConditionOpen(draft.conditions.length); setDraft({ ...draft, conditions: [...draft.conditions, item.make()] }) }}><Plus aria-hidden="true" /> {item.label}</button>
                  ))}
                </div>
              )}
            </div>
          </section>
          <section className="rule-step" aria-label="Then">
            <h3><span>3</span> Then</h3>
            <div className="rule-step-body">
              {draft.actions.map((action, index) => (
                <div key={index} className={`rule-item${actionOpen === index ? ' is-open' : ''}`}>
                  <div className="rule-item-head">
                    <button type="button" className="rule-item-title" aria-expanded={actionOpen === index} onClick={() => setActionOpen(actionOpen === index ? null : index)}>{actionTitle(action, entities)}</button>
                    <button type="button" className="rule-icon-button" aria-label="Remove this action" onClick={() => { setActionOpen(null); setDraft({ ...draft, actions: draft.actions.filter((_, at) => at !== index) }) }}><Trash2 aria-hidden="true" /></button>
                  </div>
                  {actionOpen === index && <ActionEditor action={action} entities={entities} onChange={(next) => setAction(index, next)} />}
                </div>
              ))}
              {draft.actions.length < 10 && (
                <div className="rule-add" role="group" aria-label="Add an action">
                  {NEW_ACTIONS.map((item) => (
                    <button key={item.label} type="button" onClick={() => { setActionOpen(draft.actions.length); setDraft({ ...draft, actions: [...draft.actions, item.make()] }) }}><Plus aria-hidden="true" /> {item.label}</button>
                  ))}
                </div>
              )}
              <p className="rule-hint">Rules can lock doors and close the garage, but never unlock or open them.</p>
            </div>
          </section>
        </div>
        <footer className="rule-editor-foot">
          {(error || note) && <p className={error ? 'rule-error' : 'rule-note'} role="status">{error ?? note}</p>}
          {onDelete && <button type="button" className="rule-button is-danger" disabled={busy} onClick={() => { if (window.confirm('Delete this rule?')) void act(onDelete).then((ok) => ok && onClose()) }}><Trash2 aria-hidden="true" /> Delete</button>}
          {onRunNow && <button type="button" className="rule-button" disabled={busy} onClick={() => void act(onRunNow, 'Ran the saved version just now.')}>Try it now</button>}
          <span className="rule-spacer" />
          <button type="button" className="rule-button" onClick={onClose}>Cancel</button>
          <button type="button" className="rule-button is-primary" disabled={busy || draft.actions.length === 0} onClick={() => void save()}>{isNew ? 'Add rule' : 'Save'}</button>
        </footer>
      </div>
    </div>,
    document.body,
  )
}

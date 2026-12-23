import { useState } from 'react'
import { Moon, Pencil, Plus, Power, PowerOff, Sparkles, Trash2, X } from 'lucide-react'
import {
  SCHEDULE_CHOICES, dayLabel, hoursLabel, moneyLabel, scheduleSentence, seasonSentence, stateWord, toPayload, tonightLine, timeOfDay,
  type HolidayMember, type HolidayMemberConfig, type HolidayReport, type HolidaySeason, type ScheduleKind,
} from './holidayLights'
import { holidaySuggestions, useHolidayLights } from './useHolidayLights'
import { EmptyState, InlineError, LoadingState } from './ui/StateMessages'
import { GlassCard, PageFrame } from './ui/PageFrame'
import { DeviceStage } from './ui/DeviceStage'
import { HouseArt } from './ui/DeviceArt'
import './HolidayLightsView.css'

interface HolidayLightsViewProps {
  onService: (domain: string, service: string, data: Record<string, unknown>) => Promise<unknown>
}

const BULBS = ['#ff5a4f', '#ffd166', '#5fd38d', '#5ab0ff', '#ff8ad8']

function Garland() {
  return (
    <div className="holiday-garland" aria-hidden="true">
      {Array.from({ length: 28 }, (_, index) => (
        <span key={index} style={{ background: BULBS[index % BULBS.length], animationDelay: `${(index % 7) * 0.4}s` }} />
      ))}
    </div>
  )
}

function wattsLine(member: HolidayMember) {
  if (member.wattsSource === 'sensor') return member.wattsNow !== null && member.state === 'on' ? `Using ${Math.round(member.wattsNow)} W now` : 'Measured by its power sensor'
  return `${Math.round(member.wattsUsed)} W ${member.wattsSource === 'set' ? 'set by you' : 'estimate'}`
}

function MemberCard({ member, onToggle, busy }: { member: HolidayMember; onToggle: () => void; busy: boolean }) {
  const on = member.state === 'on'
  const reachable = member.state === 'on' || member.state === 'off'
  return (
    <GlassCard as="article" className={`holiday-card ${on ? 'is-on' : ''} ${reachable ? '' : 'is-missing'}`.trim()}>
      <header className="holiday-card-head">
        <h3>{member.label}</h3>
        <button
          type="button"
          className="holiday-toggle"
          aria-pressed={on}
          aria-label={`${on ? 'Turn off' : 'Turn on'} ${member.label}`}
          disabled={!reachable || busy}
          onClick={onToggle}
        >
          <Sparkles aria-hidden="true" />
          <span>{stateWord(member.state)}</span>
        </button>
      </header>
      <p className="holiday-schedule">{scheduleSentence(member.schedule)}</p>
      <p className="holiday-tonight">{tonightLine(member)}{member.litAt && on ? ` · on since ${timeOfDay(member.litAt)}` : ''}</p>
      <dl className="holiday-figures">
        <div><dt>Tonight</dt><dd>{hoursLabel(member.hoursTonight)} · {moneyLabel(member.costTonight)}</dd></div>
        <div><dt>This season</dt><dd>{hoursLabel(member.hoursSeason)} · {moneyLabel(member.costSeason)}</dd></div>
      </dl>
      <p className="holiday-watts">{wattsLine(member)}</p>
    </GlassCard>
  )
}

const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function DayPicker({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  const [month, day] = value.split('-')
  return (
    <fieldset className="holiday-day">
      <legend>{label}</legend>
      <select aria-label={`${label} month`} value={month} onChange={(event) => onChange(`${event.target.value}-${day}`)}>
        {MONTH_NAMES.map((name, index) => <option key={name} value={String(index + 1).padStart(2, '0')}>{name}</option>)}
      </select>
      <select aria-label={`${label} day`} value={day} onChange={(event) => onChange(`${month}-${event.target.value}`)}>
        {Array.from({ length: 31 }, (_, index) => String(index + 1).padStart(2, '0')).map((text) => <option key={text} value={text}>{Number(text)}</option>)}
      </select>
    </fieldset>
  )
}

interface Draft {
  enabled: boolean
  season: HolidaySeason | null
  members: HolidayMemberConfig[]
}

function Editor({ report, onSave, onCancel, busy }: { report: HolidayReport; onSave: (draft: Draft) => void; onCancel: () => void; busy: boolean }) {
  const [draft, setDraft] = useState<Draft>(() => ({
    enabled: report.enabled,
    season: report.season,
    members: report.members.map(({ entityId, name, schedule, watts }) => ({ entityId, name, schedule: { ...schedule }, watts })),
  }))
  const [newId, setNewId] = useState('')
  const [suggestions, setSuggestions] = useState<{ entityId: string; label: string }[] | null>(null)
  const labels = new Map(report.members.map((member) => [member.entityId, member.label]))

  function change(index: number, update: Partial<HolidayMemberConfig>) {
    setDraft((current) => ({ ...current, members: current.members.map((member, at) => (at === index ? { ...member, ...update } : member)) }))
  }

  function setKind(index: number, kind: ScheduleKind) {
    const member = draft.members[index]
    change(index, { schedule: { kind, on: member.schedule.on ?? '17:00', off: member.schedule.off ?? '23:00' } })
  }

  function add(entityId: string) {
    const id = entityId.trim()
    if (!/^(switch|light)\.[a-z0-9_]+$/.test(id) || draft.members.some((member) => member.entityId === id)) return
    setDraft((current) => ({ ...current, members: [...current.members, { entityId: id, name: null, schedule: { kind: 'sunset-sunrise' }, watts: null }] }))
    setNewId('')
  }

  function loadSuggestions() {
    holidaySuggestions().then(setSuggestions).catch(() => setSuggestions([]))
  }

  const season = draft.season ?? { enabled: false, start: '11-20', end: '01-06' }
  const offered = (suggestions ?? []).filter((item) => !draft.members.some((member) => member.entityId === item.entityId))

  return (
    <div className="holiday-editor" data-swipe-ignore>
      <div className="holiday-editor-group glass">
        <label className="holiday-check">
          <input type="checkbox" checked={draft.enabled} onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} />
          Run the schedules
        </label>
        <label className="holiday-check">
          <input type="checkbox" checked={season.enabled} onChange={(event) => setDraft({ ...draft, season: { ...season, enabled: event.target.checked } })} />
          Only in season
        </label>
        {season.enabled && (
          <>
            <DayPicker label="From" value={season.start} onChange={(start) => setDraft({ ...draft, season: { ...season, start } })} />
            <DayPicker label="Until" value={season.end} onChange={(end) => setDraft({ ...draft, season: { ...season, end } })} />
            <span className="holiday-editor-note">{dayLabel(season.start)} – {dayLabel(season.end)}</span>
          </>
        )}
      </div>

      <ul className="holiday-editor-list">
        {draft.members.map((member, index) => (
          <li key={member.entityId} className="glass">
            <label className="holiday-field is-name">
              <span>Name</span>
              <input value={member.name ?? ''} placeholder={labels.get(member.entityId) ?? member.entityId} maxLength={40} onChange={(event) => change(index, { name: event.target.value })} />
            </label>
            <label className="holiday-field">
              <span>Schedule</span>
              <select value={member.schedule.kind} onChange={(event) => setKind(index, event.target.value as ScheduleKind)}>
                {SCHEDULE_CHOICES.map((choice) => <option key={choice.kind} value={choice.kind}>{choice.label}</option>)}
              </select>
            </label>
            {member.schedule.kind === 'time-time' && (
              <label className="holiday-field is-time">
                <span>On at</span>
                <input type="time" value={member.schedule.on ?? '17:00'} onChange={(event) => change(index, { schedule: { ...member.schedule, on: event.target.value } })} />
              </label>
            )}
            {(member.schedule.kind === 'time-time' || member.schedule.kind === 'sunset-time') && (
              <label className="holiday-field is-time">
                <span>Off at</span>
                <input type="time" value={member.schedule.off ?? '23:00'} onChange={(event) => change(index, { schedule: { ...member.schedule, off: event.target.value } })} />
              </label>
            )}
            <label className="holiday-field is-watts">
              <span>Watts</span>
              <input
                type="number" inputMode="numeric" min={0} max={5000} placeholder="50"
                value={member.watts ?? ''}
                onChange={(event) => change(index, { watts: event.target.value === '' ? null : Math.max(0, Math.min(5000, Number(event.target.value))) })}
              />
            </label>
            <button type="button" className="holiday-button is-icon" aria-label={`Remove ${member.name || labels.get(member.entityId) || member.entityId}`} onClick={() => setDraft({ ...draft, members: draft.members.filter((_, at) => at !== index) })}>
              <Trash2 aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>

      <div className="holiday-editor-add glass">
        {suggestions === null ? (
          <button type="button" className="holiday-button" onClick={loadSuggestions}><Plus aria-hidden="true" /> Find holiday lights</button>
        ) : offered.length ? (
          offered.map((item) => <button key={item.entityId} type="button" className="holiday-button" onClick={() => add(item.entityId)}><Plus aria-hidden="true" /> {item.label}</button>)
        ) : (
          <span className="holiday-editor-note">No other festive lights found</span>
        )}
        <label className="holiday-field is-id">
          <span>Or add by entity id</span>
          <input value={newId} placeholder="switch.porch_wreath" onChange={(event) => setNewId(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') add(newId) }} />
        </label>
        <button type="button" className="holiday-button" onClick={() => add(newId)} disabled={!newId}>Add</button>
      </div>

      <div className="holiday-editor-actions">
        <button type="button" className="holiday-button" onClick={onCancel}><X aria-hidden="true" /> Cancel</button>
        <button type="button" className="holiday-button is-primary" disabled={busy} onClick={() => onSave(draft)}>Save</button>
      </div>
    </div>
  )
}

export function HolidayLightsView({ onService }: HolidayLightsViewProps) {
  const { report, error, busy, reload, skipTonight, allLights, save } = useHolidayLights()
  const [editing, setEditing] = useState(false)

  if (!report) {
    return error ? <InlineError message={error} onRetry={() => void reload()} size="default" /> : <LoadingState label="Loading holiday lights" />
  }

  const { totals } = report
  const meta = `${totals.on} of ${report.members.length} on · ${hoursLabel(totals.hoursTonight)} tonight · ${moneyLabel(totals.costTonight)} tonight · ${moneyLabel(totals.costSeason)} this season`

  async function toggle(member: HolidayMember) {
    await onService(member.entityId.split('.')[0], member.state === 'on' ? 'turn_off' : 'turn_on', { entity_id: member.entityId })
    window.setTimeout(() => void reload(), 1500)
  }

  return (
    <section className="holiday-view" aria-label="Holiday lights">
      <Garland />
      <PageFrame
        icon={<Sparkles />}
        eyebrow={report.inSeason ? seasonSentence(report.season) : `Season: ${seasonSentence(report.season)}`}
        title={!report.enabled ? 'Schedules paused' : !report.inSeason ? 'Out of season' : report.skipTonight ? 'Skipping tonight' : 'Holiday lights'}
        tone={report.skipTonight || !report.enabled ? 'warn' : 'accent'}
        meta={meta}
        actions={editing ? undefined : (
          <>
            <button type="button" className="holiday-button" aria-pressed={report.skipTonight} disabled={busy} onClick={() => void skipTonight(!report.skipTonight)}>
              <Moon aria-hidden="true" /> {report.skipTonight ? 'Undo skip' : 'Skip tonight'}
            </button>
            <button type="button" className="holiday-button" disabled={busy || !report.members.length} onClick={() => void allLights(true)}><Power aria-hidden="true" /> All on</button>
            <button type="button" className="holiday-button" disabled={busy || !report.members.length} onClick={() => void allLights(false)}><PowerOff aria-hidden="true" /> All off</button>
            <button type="button" className="holiday-button" onClick={() => setEditing(true)}><Pencil aria-hidden="true" /> Edit</button>
          </>
        )}
      />
      {error && <InlineError message={error} />}
      {editing ? (
        <Editor
          report={report}
          busy={busy}
          onCancel={() => setEditing(false)}
          onSave={(draft) => void save(toPayload(draft)).then((next) => { if (next) setEditing(false) })}
        />
      ) : report.members.length ? (<>
        <DeviceStage slot="house" alt="Front of the house" drawn light={totals.on ? 'lamp' : 'off'} placeholder={<HouseArt festive={totals.on > 0} windows={totals.on ? 'lit' : 'dark'} />}>
          <p className="holiday-story"><strong>{totals.on ? `${totals.on} of ${report.members.length} lit` : 'All dark'}</strong><span>{hoursLabel(totals.hoursTonight)} tonight · {moneyLabel(totals.costTonight)}</span><span>{moneyLabel(totals.costSeason)} this season</span></p>
        </DeviceStage>
        <div className="holiday-grid">
          {report.members.map((member) => <MemberCard key={member.entityId} member={member} busy={busy} onToggle={() => void toggle(member)} />)}
        </div>
      </>) : (
        <EmptyState icon={<Sparkles />} title="No holiday lights yet" hint="Tap Edit to add the tree, the lawn lights or anything festive." />
      )}
    </section>
  )
}

import { useEffect, useState } from 'react'
import { BatteryLow, BatteryWarning, Check, Lightbulb, Refrigerator, Thermometer, WifiOff } from 'lucide-react'
import { apiUrl, responseError, timeoutSignal } from './api'
import { cachedJson } from './cachedFetch'
import type { DropoutDevice } from './HouseCards'
import { type DayCount, useHabits } from './useHabits'
import { GlassCard, PageFrame } from './ui/PageFrame'
import { EmptyState, LoadingState } from './ui/StateMessages'
import { PagedList } from './ui/PagedList'
import { TabPager } from './ui/TabPager'
import './HabitsView.css'

const WEEKDAY = new Intl.DateTimeFormat([], { weekday: 'narrow' })

/** Seven small bars, today last and highlighted; the usual is a faint line across. */
function WeekBars({ days, usual, label }: { days: DayCount[]; usual?: number | null; label: string }) {
  const top = Math.max(1, usual ?? 0, ...days.map((day) => day.count))
  return (
    <div className="habit-bars" role="img" aria-label={`${label}: ${days.map((day) => day.count).join(', ')} over the last ${days.length} days`}>
      {usual != null && <span className="habit-usual" style={{ bottom: `${(usual / top) * 100}%` }} aria-hidden="true" />}
      {days.map((day, index) => (
        <span key={day.date} className={`habit-bar${index === days.length - 1 ? ' is-today' : ''}`} aria-hidden="true">
          <span className="habit-bar-fill" style={{ height: `${Math.max(3, (day.count / top) * 100)}%` }} />
          <small>{WEEKDAY.format(new Date(`${day.date}T12:00:00`))}</small>
        </span>
      ))}
    </div>
  )
}

function usePantryRule(ruleId: string | null, enabled: boolean, onChanged: () => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function turnOn() {
    setBusy(true)
    setError(null)
    try {
      let id = ruleId
      if (!id) {
        const created = await fetch(apiUrl('rules/templates/pantry-light'), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}', signal: timeoutSignal(15_000) })
        if (!created.ok) throw await responseError(created, 'Could not add the rule')
        id = (await created.json() as { id: string }).id
      }
      const response = await fetch(apiUrl(`rules/${encodeURIComponent(id)}/enabled`), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled: true }), signal: timeoutSignal(15_000) })
      if (!response.ok) throw await responseError(response, 'Could not turn the rule on')
      onChanged()
    } catch (ruleError) {
      setError(ruleError instanceof Error ? ruleError.message : 'Could not turn the rule on')
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, turnOn, enabled }
}

/** Habits' two screens: the patterns, then the things to fix. */
const HABITS_TABS = [
  { id: 'patterns', label: 'Kitchen & thermostat' },
  { id: 'devices', label: 'Batteries & devices' },
] as const

interface HabitsViewProps {
  /** The screen shown (an index into HABITS_TABS); the shell keeps it so rotation and the URL follow. */
  slide?: number
  onSelectSlide?: (index: number) => void
}

export function HabitsView({ slide, onSelectSlide }: HabitsViewProps) {
  // Kept here when the shell does not keep it (a page shown on its own).
  const [ownSlide, setOwnSlide] = useState(0)
  const selectSlide = onSelectSlide ?? setOwnSlide
  const tab = HABITS_TABS[Math.max(0, Math.min(onSelectSlide ? slide ?? 0 : ownSlide, HABITS_TABS.length - 1))].id
  const { habits, batteries, failed, markReplaced, reload } = useHabits()
  const [dropouts, setDropouts] = useState<DropoutDevice[] | null>(null)
  const [replacing, setReplacing] = useState<string | null>(null)
  const [batteryError, setBatteryError] = useState<string | null>(null)
  const pantry = habits?.pantry ?? null
  const rule = usePantryRule(pantry?.rule?.id ?? null, Boolean(pantry?.rule?.enabled), () => void reload())

  useEffect(() => {
    const abort = new AbortController()
    cachedJson<{ devices: DropoutDevice[] }>('insights/dropouts?days=7', 'insights/dropouts?days=7', 30 * 60_000, { signal: abort.signal })
      .then((body) => setDropouts(body.devices))
      .catch(() => setDropouts([]))
    return () => abort.abort()
  }, [])

  if (!habits && !batteries) {
    return (
      <PageFrame eyebrow="Your home" title="Habits" icon={<Refrigerator />}>
        {failed ? <EmptyState title="Couldn't read the house's history" /> : <LoadingState label="Reading a week of history" />}
      </PageFrame>
    )
  }

  const fridge = habits?.fridge ?? null
  const thermostat = habits?.thermostat ?? null
  const flaky = (dropouts ?? []).filter((device) => device.kind === 'device')
  const toFix = (batteries?.filter((battery) => !battery.replacedOn && battery.severity === 'critical').length ?? 0) + flaky.length

  return (
    <PageFrame eyebrow="Your home" title="Habits" icon={<Refrigerator />} meta="Last 7 days" className="habits-view">
      <div className="habits-grid" id="habits-panel" role="tabpanel" aria-labelledby={`habits-tab-${tab}`}>
        {tab === 'patterns' && <>
        <GlassCard as="section" className="habit-card" aria-label="Kitchen">
          <header><Refrigerator size={18} aria-hidden="true" /><h3>Kitchen</h3></header>
          {fridge ? (
            <>
              <p className="habit-figure"><strong className="reading">{fridge.today}</strong><span>fridge opens today{fridge.usual != null ? ` · usually ${Math.round(fridge.usual)}` : ''}</span></p>
              <WeekBars days={fridge.perDay} usual={fridge.usual} label="Fridge opens per day" />
              {fridge.busier && <p className="habit-note is-warn">A busier day than usual for the fridge.</p>}
            </>
          ) : <p className="habit-note">No fridge door sensor found.</p>}
          {pantry && (
            <div className="habit-sub">
              <p className="habit-sub-title"><Lightbulb size={16} aria-hidden="true" />Pantry light</p>
              <p className="habit-note">
                {pantry.onNow ? `On now, for ${pantry.onForMin} min. ` : ''}
                {pantry.minutesToday} min on today. {pantry.longSessions ? `Left on past ${pantry.longMinutes} min ${pantry.longSessions}× this week.` : `Never left on past ${pantry.longMinutes} min this week.`}
              </p>
              {pantry.rule?.enabled
                ? <p className="habit-ok"><Check size={16} aria-hidden="true" />Turns off by itself 2 min after the door closes.</p>
                : <button type="button" className="habit-action" disabled={rule.busy} onClick={() => void rule.turnOn()}>{rule.busy ? 'Turning on…' : 'Turn it off 2 min after the door closes'}</button>}
              {rule.error && <p className="detail-error" role="alert">{rule.error}</p>}
            </div>
          )}
        </GlassCard>

        <GlassCard as="section" className={`habit-card${thermostat?.status === 'flip-flop' ? ' is-warn' : ''}`} aria-label="Thermostat">
          <header><Thermometer size={18} aria-hidden="true" /><h3>Thermostat</h3></header>
          {thermostat ? (
            <>
              <p className="habit-figure"><strong className="reading">{thermostat.today}</strong><span>heat ↔ cool switches today · {thermostat.week} this week</span></p>
              <WeekBars days={thermostat.perDay} label="Heat and cool switches per day" />
              <p className={`habit-note${thermostat.status === 'flip-flop' ? ' is-warn' : ''}`}>{thermostat.advice}</p>
            </>
          ) : <p className="habit-note">No thermostat found.</p>}
        </GlassCard>
        </>}

        {tab === 'devices' && <>
        <GlassCard as="section" className="habit-card" aria-label="Batteries">
          <header><BatteryWarning size={18} aria-hidden="true" /><h3>Batteries</h3></header>
          {batteries && batteries.length ? (
            <PagedList className="habit-list" label="Low batteries" items={batteries} render={(battery) => (
                <li key={battery.entityId} className={`is-${battery.severity}`}>
                  <BatteryLow size={18} aria-hidden="true" />
                  <span className="habit-list-name">{battery.name}<small>{battery.replacedOn ? `Marked replaced ${battery.replacedOn}; waiting for a new reading` : battery.severity === 'critical' ? 'Replace soon' : 'Getting low'}</small></span>
                  <strong className="reading">{battery.level}%</strong>
                  {!battery.replacedOn && (
                    <button type="button" className="habit-action" disabled={replacing === battery.entityId} onClick={() => {
                      setReplacing(battery.entityId)
                      setBatteryError(null)
                      markReplaced(battery.entityId).catch((error: unknown) => setBatteryError(error instanceof Error ? error.message : 'Could not save')).finally(() => setReplacing(null))
                    }}>Replaced</button>
                  )}
                </li>
            )} />
          ) : <p className="habit-ok"><Check size={16} aria-hidden="true" />{batteries ? 'Every battery is above 30%.' : 'Checking batteries…'}</p>}
          {batteryError && <p className="detail-error" role="alert">{batteryError}</p>}
        </GlassCard>
        <GlassCard as="section" className="habit-card" aria-label="Keeps dropping off">
          <header><WifiOff size={18} aria-hidden="true" /><h3>Keeps dropping off</h3></header>
          {dropouts === null ? <p className="habit-note">Reading a week of history…</p> : flaky.length ? (
            <PagedList className="habit-list" label="Devices that keep dropping off" items={flaky} render={(device) => (
                <li key={device.entityId}>
                  <WifiOff size={18} aria-hidden="true" />
                  <span className="habit-list-name">{device.name}<small>{device.usualHour != null ? `Usually around ${device.usualHour}:00` : `${device.dropouts} times this week`}</small></span>
                  <strong className="reading">{device.perDay}<small>/day</small></strong>
                </li>
            )} />
          ) : <p className="habit-ok"><Check size={16} aria-hidden="true" />No device kept dropping off this week.</p>}
        </GlassCard>
        </>}
      </div>
      <TabPager
        label="Habits screens"
        idPrefix="habits"
        active={tab}
        onChange={(id) => selectSlide(HABITS_TABS.findIndex((item) => item.id === id))}
        tabs={HABITS_TABS.map((item) => ({ ...item, badge: item.id === 'devices' ? toFix : 0 }))}
      />
    </PageFrame>
  )
}

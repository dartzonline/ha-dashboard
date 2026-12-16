import { useEffect, useMemo, useState } from 'react'
import type { LucideIcon } from 'lucide-react'
import { Activity, Bot, ChevronLeft, ChevronRight, DoorOpen, Droplets, Lightbulb, Lock, ScrollText, Search, Shield, Thermometer, ToggleRight, Tv, User, X } from 'lucide-react'
import { clockTime, dayLabel, fetchLog, isoDay, logFilters, logQueryString, shiftDay } from './houseLog'
import type { LogEvent, LogFilter, LogQuery, LogResponse } from './houseLog'
import { PageFrame } from './ui/PageFrame'
import './HouseLogView.css'

const kindIcons: Record<string, LucideIcon> = {
  door: DoorOpen, motion: Activity, water: Droplets, lock: Lock, light: Lightbulb, switch: ToggleRight,
  climate: Thermometer, media: Tv, presence: User, vacuum: Bot, alarm: Shield,
}

const REFRESH_MS = 60_000

type Loaded = { key: string; data: LogResponse | null; error: string | null }

/** "When did the patio door open yesterday?" -- every door, lock, light and arrival, kept 90 days. */
export function HouseLogView() {
  const today = isoDay(new Date())
  const [day, setDay] = useState<string | null>(null)
  const [filter, setFilter] = useState<LogFilter>('all')
  const [searchText, setSearchText] = useState('')
  const [search, setSearch] = useState('')
  const [entity, setEntity] = useState<{ id: string; name: string } | null>(null)
  const [tick, setTick] = useState(0)
  const [loaded, setLoaded] = useState<Loaded | null>(null)

  const chosenDay = day ?? today
  const query: LogQuery = useMemo(() => ({ day: chosenDay, filter, search, entityId: entity?.id ?? null }), [chosenDay, filter, search, entity])
  const key = logQueryString(query)
  const spanning = Boolean(entity || search.trim())

  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(searchText), 300)
    return () => window.clearTimeout(timer)
  }, [searchText])

  useEffect(() => {
    const timer = window.setInterval(() => setTick((value) => value + 1), REFRESH_MS)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    const abort = new AbortController()
    fetchLog(query, abort.signal)
      .then((data) => setLoaded({ key, data, error: null }))
      .catch((failure: unknown) => {
        if (abort.signal.aborted) return
        setLoaded((previous) => ({ key, data: previous?.data ?? null, error: failure instanceof Error ? failure.message : 'Could not load the house log' }))
      })
    return () => abort.abort()
  }, [query, key, tick])

  const loading = loaded?.key !== key
  const events = useMemo(() => loaded?.data?.events ?? [], [loaded])
  const meta = loading ? 'Loading…' : `${events.length}${events.length >= 300 ? '+' : ''} event${events.length === 1 ? '' : 's'}`
  const keptDays = loaded?.data?.days ?? []
  const oldestDay = keptDays[keptDays.length - 1]

  const groups = useMemo(() => groupByDay(events), [events])

  return (
    <PageFrame className="house-log" eyebrow="House log" title={spanning ? 'Search results' : dayLabel(chosenDay, today)} icon={<ScrollText size={22} />} meta={meta}>
      <div className="house-log-toolbar" data-swipe-ignore>
        <div className="house-log-days" aria-label="Choose a day">
          <button type="button" className="house-log-step" aria-label="Previous day" disabled={spanning || (oldestDay !== undefined && chosenDay <= oldestDay)} onClick={() => setDay(shiftDay(chosenDay, -1))}><ChevronLeft size={20} aria-hidden="true" /></button>
          <input
            type="date" className="house-log-date" value={chosenDay} max={today} min={oldestDay} disabled={spanning} aria-label="Day"
            onChange={(event) => { if (event.target.value) setDay(event.target.value > today ? today : event.target.value) }}
          />
          <button type="button" className="house-log-step" aria-label="Next day" disabled={spanning || chosenDay >= today} onClick={() => setDay(shiftDay(chosenDay, 1))}><ChevronRight size={20} aria-hidden="true" /></button>
          {chosenDay !== today && !spanning && <button type="button" className="house-log-chip" onClick={() => setDay(null)}>Today</button>}
        </div>
        <label className="house-log-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" value={searchText} placeholder="Search, e.g. patio" aria-label="Search the house log" onChange={(event) => setSearchText(event.target.value)} />
          {searchText && <button type="button" aria-label="Clear search" onClick={() => { setSearchText(''); setSearch('') }}><X size={16} aria-hidden="true" /></button>}
        </label>
      </div>

      <div className="house-log-filters" role="group" aria-label="Show" data-swipe-ignore>
        {logFilters.map((item) => (
          <button key={item.id} type="button" className={`house-log-chip${filter === item.id ? ' active' : ''}`} aria-pressed={filter === item.id} onClick={() => setFilter(item.id)}>{item.label}</button>
        ))}
        {entity && (
          <button type="button" className="house-log-chip active entity" onClick={() => setEntity(null)} aria-label={`Stop showing only ${entity.name}`}>
            {entity.name}<X size={14} aria-hidden="true" />
          </button>
        )}
      </div>

      {spanning && <p className="house-log-note">Looking back through every saved day{oldestDay ? ` (since ${dayLabel(oldestDay, today)})` : ''}.</p>}
      {loaded?.error && <p className="detail-error" role="alert">{loaded.error}</p>}

      {!loading && events.length === 0 && !loaded?.error && (
        <p className="house-log-empty">{spanning ? 'Nothing found.' : 'Nothing logged this day yet.'}</p>
      )}

      <div className="house-log-scroll">
        {groups.map((group) => (
          <section key={group.day} className="house-log-group">
            {(spanning || groups.length > 1) && <h3 className="detail-subheading">{dayLabel(group.day, today)}</h3>}
            <ol className="house-log-list">
              {group.events.map((event, index) => (
                <LogRow key={`${event.at}-${event.entityId}-${index}`} event={event} selected={entity?.id === event.entityId} onPick={() => setEntity(entity?.id === event.entityId ? null : { id: event.entityId, name: event.name })} />
              ))}
            </ol>
          </section>
        ))}
      </div>
    </PageFrame>
  )
}

function LogRow({ event, selected, onPick }: { event: LogEvent; selected: boolean; onPick: () => void }) {
  const Icon = kindIcons[event.kind] ?? ScrollText
  return (
    <li>
      <button type="button" className={`house-log-row${selected ? ' selected' : ''}`} onClick={onPick} title={selected ? 'Show everything again' : `Show only ${event.name}`}>
        <span className={`house-log-icon kind-${event.kind}`} aria-hidden="true"><Icon size={18} /></span>
        <span className="house-log-text">{event.text}</span>
        <time dateTime={event.at}>{clockTime(event.at)}</time>
      </button>
    </li>
  )
}

function groupByDay(events: LogEvent[]): { day: string; events: LogEvent[] }[] {
  const groups: { day: string; events: LogEvent[] }[] = []
  for (const event of events) {
    const day = isoDay(new Date(event.at))
    const last = groups[groups.length - 1]
    if (last && last.day === day) last.events.push(event)
    else groups.push({ day, events: [event] })
  }
  return groups
}

export default HouseLogView

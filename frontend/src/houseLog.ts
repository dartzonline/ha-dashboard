import { apiUrl, responseError, timeoutSignal } from './api'

export type LogKind = 'door' | 'motion' | 'water' | 'lock' | 'light' | 'switch' | 'climate' | 'media' | 'presence' | 'vacuum' | 'alarm'

export interface LogEvent {
  at: string
  entityId: string
  name: string
  kind: LogKind | string
  from: string | null
  to: string
  /** The backend's sentence: "Patio door opened". */
  text: string
}

export interface LogResponse {
  day: string | null
  events: LogEvent[]
  days: string[]
  filters: string[]
}

export type LogFilter = 'all' | 'doors' | 'locks' | 'lights' | 'motion' | 'people'

export const logFilters: { id: LogFilter; label: string }[] = [
  { id: 'all', label: 'Everything' },
  { id: 'doors', label: 'Doors' },
  { id: 'locks', label: 'Locks' },
  { id: 'lights', label: 'Lights' },
  { id: 'motion', label: 'Motion' },
  { id: 'people', label: 'People' },
]

export interface LogQuery {
  day: string | null
  filter: LogFilter
  search: string
  entityId: string | null
}

export function logQueryString(query: LogQuery): string {
  const params = new URLSearchParams()
  // An entity or a search looks back through every kept day; otherwise it is one day.
  if (query.day && !query.entityId && !query.search.trim()) params.set('day', query.day)
  if (query.filter !== 'all') params.set('filter', query.filter)
  if (query.search.trim()) params.set('q', query.search.trim())
  if (query.entityId) params.set('entity', query.entityId)
  params.set('limit', '300')
  return params.toString()
}

export async function fetchLog(query: LogQuery, signal?: AbortSignal): Promise<LogResponse> {
  const response = await fetch(apiUrl(`log?${logQueryString(query)}`), { cache: 'no-store', signal: signal ?? timeoutSignal(15_000) })
  if (!response.ok) throw await responseError(response, 'Could not load the house log')
  return response.json() as Promise<LogResponse>
}

/** Local calendar day as YYYY-MM-DD. */
export function isoDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

export function shiftDay(day: string, delta: number): string {
  const [year, month, date] = day.split('-').map(Number)
  return isoDay(new Date(year, month - 1, date + delta))
}

/** "Today", "Yesterday", or "Mon, Dec 14". */
export function dayLabel(day: string, today: string): string {
  if (day === today) return 'Today'
  if (day === shiftDay(today, -1)) return 'Yesterday'
  const [year, month, date] = day.split('-').map(Number)
  return new Date(year, month - 1, date).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
}

/** "4:12 pm". */
export function clockTime(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }).replace(/\s?([AP])M$/i, (_, half: string) => ` ${half.toLowerCase()}m`)
}

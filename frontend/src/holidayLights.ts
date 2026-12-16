/** Types and wording for the Holiday lights page (backend: backend/app/holiday_lights.py). */

export type ScheduleKind = 'sunset-sunrise' | 'sunset-time' | 'time-time' | 'always'

export interface HolidaySchedule {
  kind: ScheduleKind
  on?: string | null
  off?: string | null
}

export interface HolidaySeason {
  enabled: boolean
  start: string // MM-DD
  end: string // MM-DD
}

export interface HolidayMemberConfig {
  entityId: string
  name?: string | null
  schedule: HolidaySchedule
  watts?: number | null
}

export type MemberStatus = 'on' | 'off' | 'out' | 'skipped' | 'unknown' | 'paused'

export interface HolidayMember extends HolidayMemberConfig {
  label: string
  state: string
  status: MemberStatus
  tonightOn: string | null
  tonightOff: string | null
  litAt: string | null
  hoursTonight: number
  hoursSeason: number
  costTonight: number
  costSeason: number
  powerSensor: string | null
  wattsNow: number | null
  wattsUsed: number
  wattsSource: 'sensor' | 'set' | 'default'
}

export interface HolidayReport {
  enabled: boolean
  season: HolidaySeason | null
  inSeason: boolean
  skipTonight: boolean
  ratePerKwh: number
  members: HolidayMember[]
  totals: { hoursTonight: number; costTonight: number; costSeason: number; on: number }
  failed?: string[]
  added?: boolean
}

export const SCHEDULE_CHOICES: { kind: ScheduleKind; label: string }[] = [
  { kind: 'sunset-sunrise', label: 'Sunset to sunrise' },
  { kind: 'sunset-time', label: 'Sunset to a time' },
  { kind: 'time-time', label: 'Between two times' },
  { kind: 'always', label: 'Always on' },
]

/** "23:00" -> "11:00 pm", "07:05" -> "7:05 am". */
export function clockLabel(hhmm: string | null | undefined): string {
  if (!hhmm) return ''
  const [hourText, minute] = hhmm.split(':')
  const hour = Number(hourText)
  if (!Number.isFinite(hour) || minute === undefined) return hhmm
  const suffix = hour < 12 ? 'am' : 'pm'
  const twelve = hour % 12 === 0 ? 12 : hour % 12
  return `${twelve}:${minute} ${suffix}`
}

/** An ISO time as "5:31 pm". */
export function timeOfDay(iso: string | null | undefined): string {
  if (!iso) return ''
  const moment = new Date(iso)
  if (Number.isNaN(moment.getTime())) return ''
  const hh = String(moment.getHours()).padStart(2, '0')
  const mm = String(moment.getMinutes()).padStart(2, '0')
  return clockLabel(`${hh}:${mm}`)
}

export function scheduleSentence(schedule: HolidaySchedule): string {
  switch (schedule.kind) {
    case 'sunset-time':
      return `Sunset to ${clockLabel(schedule.off)}`
    case 'time-time':
      return `${clockLabel(schedule.on)} to ${clockLabel(schedule.off)}`
    case 'always':
      return 'Always on'
    default:
      return 'Sunset to sunrise'
  }
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "11-20" -> "Nov 20". */
export function dayLabel(mmdd: string): string {
  const [month, day] = mmdd.split('-').map(Number)
  return month >= 1 && month <= 12 && day ? `${MONTHS[month - 1]} ${day}` : mmdd
}

export function seasonSentence(season: HolidaySeason | null): string {
  if (!season || !season.enabled) return 'Every night of the year'
  return `${dayLabel(season.start)} – ${dayLabel(season.end)}`
}

export function hoursLabel(hours: number): string {
  if (hours <= 0) return '0 h'
  if (hours < 1) return `${Math.round(hours * 60)} min`
  return `${hours < 10 ? hours.toFixed(1) : Math.round(hours)} h`
}

export function moneyLabel(amount: number): string {
  if (amount > 0 && amount < 0.01) return 'under 1¢'
  return amount < 1 ? `${Math.round(amount * 100)}¢` : `$${amount.toFixed(2)}`
}

/** What a card says about tonight, in one line. */
export function tonightLine(member: HolidayMember): string {
  if (member.status === 'out') return 'Out of season'
  if (member.status === 'paused') return 'Schedule paused'
  if (member.status === 'skipped') return 'Skipping tonight'
  if (member.schedule.kind === 'always') return 'On all the time'
  const on = timeOfDay(member.tonightOn)
  const off = timeOfDay(member.tonightOff)
  if (!on || !off) return 'Waiting for sunset times'
  return `Tonight ${on} – ${off}`
}

export function stateWord(state: string): string {
  if (state === 'on') return 'On'
  if (state === 'off') return 'Off'
  if (state === 'unavailable' || state === 'missing') return 'Not responding'
  return state.charAt(0).toUpperCase() + state.slice(1)
}

/** The editable part of a report, ready to PUT back. */
export function toPayload(report: { enabled: boolean; season: HolidaySeason | null; members: HolidayMemberConfig[] }) {
  return {
    enabled: report.enabled,
    season: report.season,
    members: report.members.map(({ entityId, name, schedule, watts }) => ({
      entityId,
      name: name?.trim() || null,
      schedule: {
        kind: schedule.kind,
        on: schedule.kind === 'time-time' ? schedule.on ?? '17:00' : null,
        off: schedule.kind === 'sunset-time' || schedule.kind === 'time-time' ? schedule.off ?? '23:00' : null,
      },
      watts: watts ?? null,
    })),
  }
}

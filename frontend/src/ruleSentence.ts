import { friendlyName } from './entityNames'
import type { HAEntity } from './types'

export type RuleMode = 'home' | 'away' | 'night' | 'guest' | 'vacation'

export type RuleTrigger =
  | { type: 'state'; entityId: string; to: string; forMinutes: number }
  | { type: 'time'; at: string; weekdays: number[] }
  | { type: 'sun'; event: 'sunset' | 'sunrise'; offsetMinutes: number }
  | { type: 'mode'; mode: RuleMode }
  | { type: 'presence'; event: 'everyone_left' | 'first_home' }

export type RuleCondition =
  | { type: 'mode'; modes: RuleMode[] }
  | { type: 'time'; after: string; before: string }
  | { type: 'state'; entityId: string; state: string }
  | { type: 'sun'; sun: 'up' | 'down' }
  | { type: 'open' }

export type RuleAction =
  | { type: 'service'; entityId: string; service: string }
  | { type: 'mode'; mode: RuleMode }
  | { type: 'wait'; minutes: number }
  | { type: 'notify'; message: string; listOpen?: boolean }
  | { type: 'panel'; message: string }

export interface RuleRun { at: number; ok: boolean; text: string }

export interface RuleDraft {
  name: string
  enabled: boolean
  trigger: RuleTrigger
  conditions: RuleCondition[]
  actions: RuleAction[]
  template?: string
}

export interface Rule extends RuleDraft {
  id: string
  lastRun: RuleRun | null
  broken: string | null
  waitingUntil: number | null
}

export type Entities = Map<string, HAEntity>

export function emptyDraft(): RuleDraft {
  return { name: '', enabled: true, trigger: { type: 'state', entityId: '', to: 'off', forMinutes: 0 }, conditions: [], actions: [] }
}

export const MODE_LABELS: Record<RuleMode, string> = { home: 'Home', away: 'Away', night: 'Night', guest: 'Guest', vacation: 'Vacation' }
export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** What rules may do to each kind of device. No unlock, no opening a garage: the add-on refuses those too. */
export const ACTION_SERVICES: Record<string, { service: string; label: string }[]> = {
  light: [{ service: 'turn_on', label: 'Turn on' }, { service: 'turn_off', label: 'Turn off' }, { service: 'toggle', label: 'Switch' }],
  switch: [{ service: 'turn_on', label: 'Turn on' }, { service: 'turn_off', label: 'Turn off' }, { service: 'toggle', label: 'Switch' }],
  fan: [{ service: 'turn_on', label: 'Turn on' }, { service: 'turn_off', label: 'Turn off' }, { service: 'toggle', label: 'Switch' }],
  input_boolean: [{ service: 'turn_on', label: 'Turn on' }, { service: 'turn_off', label: 'Turn off' }],
  media_player: [{ service: 'turn_on', label: 'Turn on' }, { service: 'turn_off', label: 'Turn off' }],
  cover: [{ service: 'open_cover', label: 'Open' }, { service: 'close_cover', label: 'Close' }],
  lock: [{ service: 'lock', label: 'Lock' }],
}

const GARAGE_WORDS = ['garage', 'garrage', 'gate', 'ratgdo']

export function isGarageLike(entityId: string, entity?: HAEntity) {
  const deviceClass = entity?.attributes.device_class
  if (deviceClass === 'garage' || deviceClass === 'gate') return true
  const text = `${entityId} ${String(entity?.attributes.friendly_name ?? '')}`.toLowerCase()
  return GARAGE_WORDS.some((word) => text.includes(word))
}

/** The services offered for one device: a garage door can be closed but never opened. */
export function servicesFor(entityId: string, entity?: HAEntity) {
  const domain = entityId.split('.')[0]
  const options = ACTION_SERVICES[domain] ?? []
  return domain === 'cover' && isGarageLike(entityId, entity) ? options.filter((option) => option.service !== 'open_cover') : options
}

/** The states a trigger or condition can watch for, by kind of device, in words. */
export function stateChoices(entityId: string, entity?: HAEntity): { value: string; label: string }[] {
  const domain = entityId.split('.')[0]
  const deviceClass = String(entity?.attributes.device_class ?? '')
  if (domain === 'binary_sensor') {
    if (['door', 'window', 'opening', 'garage_door'].includes(deviceClass)) return [{ value: 'on', label: 'open' }, { value: 'off', label: 'closed' }]
    if (['motion', 'occupancy', 'presence'].includes(deviceClass)) return [{ value: 'on', label: 'sees motion' }, { value: 'off', label: 'clear' }]
    return [{ value: 'on', label: 'on' }, { value: 'off', label: 'off' }]
  }
  if (domain === 'cover') return [{ value: 'open', label: 'open' }, { value: 'closed', label: 'closed' }]
  if (domain === 'lock') return [{ value: 'locked', label: 'locked' }, { value: 'unlocked', label: 'unlocked' }]
  if (domain === 'media_player') return [{ value: 'playing', label: 'playing' }, { value: 'paused', label: 'paused' }, { value: 'off', label: 'off' }]
  if (domain === 'device_tracker' || domain === 'person') return [{ value: 'home', label: 'home' }, { value: 'not_home', label: 'away' }]
  return [{ value: 'on', label: 'on' }, { value: 'off', label: 'off' }]
}

function stateWord(entityId: string, state: string, entities: Entities) {
  return stateChoices(entityId, entities.get(entityId)).find((choice) => choice.value === state)?.label ?? state.replaceAll('_', ' ')
}

function nameOf(entityId: string, entities: Entities) {
  const entity = entities.get(entityId)
  return entity ? friendlyName(entity) : entityId.split('.')[1]?.replaceAll('_', ' ') ?? entityId
}

/** 21:05 -> 9:05 pm. */
export function clockWords(value: string) {
  const [hours, minutes] = value.split(':').map(Number)
  if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return value
  const suffix = hours < 12 ? 'am' : 'pm'
  return `${hours % 12 || 12}:${String(minutes).padStart(2, '0')} ${suffix}`
}

function minutesWords(minutes: number) {
  if (minutes >= 60 && minutes % 60 === 0) return minutes === 60 ? '1 hour' : `${minutes / 60} hours`
  return minutes === 1 ? '1 minute' : `${minutes} minutes`
}

function joinWords(parts: string[]) {
  if (parts.length <= 1) return parts.join('')
  return `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}`
}

function daysWords(days: number[]) {
  if (!days.length || days.length === 7) return ''
  const key = [...days].sort().join(',')
  if (key === '0,1,2,3,4') return ' on weekdays'
  if (key === '5,6') return ' on weekends'
  return ` on ${joinWords([...days].sort().map((day) => WEEKDAYS[day]))}`
}

export function triggerWords(trigger: RuleTrigger, entities: Entities) {
  switch (trigger.type) {
    case 'state': {
      const held = trigger.forMinutes > 0 ? ` for ${minutesWords(trigger.forMinutes)}` : ''
      return `${nameOf(trigger.entityId, entities)} is ${stateWord(trigger.entityId, trigger.to, entities)}${held}`
    }
    case 'time':
      return `it is ${clockWords(trigger.at)}${daysWords(trigger.weekdays)}`
    case 'sun': {
      const offset = Math.abs(trigger.offsetMinutes)
      if (!offset) return `it is ${trigger.event}`
      return `it is ${minutesWords(offset)} ${trigger.offsetMinutes < 0 ? 'before' : 'after'} ${trigger.event}`
    }
    case 'mode':
      return `the home mode changes to ${MODE_LABELS[trigger.mode]}`
    case 'presence':
      return trigger.event === 'everyone_left' ? 'everyone leaves' : 'the first person gets home'
  }
}

export function conditionWords(condition: RuleCondition, entities: Entities) {
  switch (condition.type) {
    case 'mode':
      return `the mode is ${condition.modes.map((mode) => MODE_LABELS[mode]).join(' or ')}`
    case 'time':
      return `it is between ${clockWords(condition.after)} and ${clockWords(condition.before)}`
    case 'state':
      return `${nameOf(condition.entityId, entities)} is ${stateWord(condition.entityId, condition.state, entities)}`
    case 'sun':
      return condition.sun === 'down' ? 'it is dark' : 'it is light out'
    case 'open':
      return 'a door is unlocked or open'
  }
}

export function actionWords(action: RuleAction, entities: Entities) {
  switch (action.type) {
    case 'service': {
      const option = Object.values(ACTION_SERVICES).flat().find((item) => item.service === action.service)
      return `${(option?.label ?? action.service).toLowerCase()} ${nameOf(action.entityId, entities)}`
    }
    case 'mode':
      return `set the mode to ${MODE_LABELS[action.mode]}`
    case 'wait':
      return `wait ${minutesWords(action.minutes)}`
    case 'notify':
      return `send a phone alert "${action.message}"`
    case 'panel':
      return `show "${action.message}" on the panel`
  }
}

/** "When Pantry door is closed for 2 minutes, turn off Pantry light." */
export function ruleSentence(rule: Pick<RuleDraft, 'trigger' | 'conditions' | 'actions'>, entities: Entities) {
  const when = `When ${triggerWords(rule.trigger, entities)}`
  const only = rule.conditions.length ? ` and ${joinWords(rule.conditions.map((condition) => conditionWords(condition, entities)))}` : ''
  const does = rule.actions.length ? joinWords(rule.actions.map((action) => actionWords(action, entities))) : 'do nothing yet'
  return `${when}${only}, ${does}.`
}

/** "5 min ago", "Yesterday 9:12 pm", "Never". */
export function ranWords(at: number | null | undefined, now: number) {
  if (!at) return 'Never ran'
  const seconds = Math.max(0, now / 1000 - at)
  if (seconds < 60) return 'Just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  const date = new Date(at * 1000)
  const clock = clockWords(`${date.getHours()}:${String(date.getMinutes()).padStart(2, '0')}`)
  const today = new Date(now)
  const yesterday = new Date(now - 86_400_000)
  if (date.toDateString() === today.toDateString()) return `Today ${clock}`
  if (date.toDateString() === yesterday.toDateString()) return `Yesterday ${clock}`
  return `${date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} ${clock}`
}

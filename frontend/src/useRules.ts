import { useCallback, useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'
import type { Rule, RuleDraft } from './ruleSentence'

export interface RuleTemplate {
  id: string
  title: string
  description: string
  needsLights?: boolean
  rule: Partial<RuleDraft>
}

export interface RuleActivity { at: number; ok: boolean; text: string; ruleId: string; ruleName: string }
export interface RuleMessage { id: string; at: number; ruleId: string; ruleName: string; message: string }
export interface PresenceEvent { at: number; kind: string; who: string | null; text: string; leftBehind?: string[] }

export interface PresenceStatus {
  people: { phone: string; name: string; home: boolean }[]
  anyoneHome: boolean
  events: PresenceEvent[]
  lastArrival: PresenceEvent | null
  lastDeparture: PresenceEvent | null
  settings: { departureCheck: boolean }
}

interface RulesState {
  rules: Rule[]
  maxRules: number
  settings: { departureCheck: boolean }
}

const POLL_MS = 30_000

async function send(path: string, method: string, body?: unknown) {
  const response = await fetch(apiUrl(path), {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: timeoutSignal(15_000),
  })
  if (!response.ok) throw await responseError(response, 'That did not work')
  return response.json()
}

async function read<T>(path: string): Promise<T | null> {
  try {
    const response = await fetch(apiUrl(path), { signal: timeoutSignal(15_000) })
    return response.ok ? await response.json() as T : null
  } catch {
    return null
  }
}

/** Rules, their recent activity and the arrivals history from the add-on, polled twice a minute. */
export function useRules() {
  const [state, setState] = useState<RulesState | null>(null)
  const [activity, setActivity] = useState<RuleActivity[]>([])
  const [messages, setMessages] = useState<RuleMessage[]>([])
  const [presence, setPresence] = useState<PresenceStatus | null>(null)
  const [templates, setTemplates] = useState<RuleTemplate[]>([])
  const [failed, setFailed] = useState(false)

  const load = useCallback(async () => {
    const [rules, recent, people] = await Promise.all([
      read<RulesState>('rules'),
      read<{ activity: RuleActivity[]; messages: RuleMessage[] }>('rules/activity'),
      read<PresenceStatus>('presence'),
    ])
    setFailed(!rules)
    if (rules) setState(rules)
    if (recent) { setActivity(recent.activity); setMessages(recent.messages) }
    if (people) setPresence(people)
  }, [])

  useEffect(() => {
    const first = window.setTimeout(() => {
      void load()
      void read<{ templates: RuleTemplate[] }>('rules/templates').then((data) => { if (data) setTemplates(data.templates) })
    }, 0)
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [load])

  async function after<T>(work: Promise<T>) {
    const result = await work
    await load()
    return result
  }

  return {
    rules: state?.rules ?? [],
    maxRules: state?.maxRules ?? 100,
    settings: state?.settings ?? { departureCheck: true },
    loaded: state !== null,
    failed,
    activity,
    messages,
    presence,
    templates,
    reload: load,
    create: (draft: RuleDraft) => after(send('rules', 'POST', draft)),
    update: (id: string, draft: RuleDraft) => after(send(`rules/${encodeURIComponent(id)}`, 'PUT', draft)),
    setEnabled: (id: string, enabled: boolean) => after(send(`rules/${encodeURIComponent(id)}/enabled`, 'PUT', { enabled })),
    remove: (id: string) => after(send(`rules/${encodeURIComponent(id)}`, 'DELETE')),
    runNow: (id: string) => after(send(`rules/${encodeURIComponent(id)}/run`, 'POST')),
    addTemplate: (id: string, entityIds?: string[]) => after(send(`rules/templates/${encodeURIComponent(id)}`, 'POST', entityIds ? { entityIds } : {})),
    saveSettings: (departureCheck: boolean) => after(send('rules/settings', 'PUT', { departureCheck })),
    dismissMessage: (id: string) => after(send(`rules/messages/${encodeURIComponent(id)}/dismiss`, 'POST')),
  }
}

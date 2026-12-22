import { useCallback, useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'
import { cachedJson } from './cachedFetch'

export type ReviewKind = 'week' | 'month' | 'now'

export interface ReviewFact {
  id: string
  name: string
  measure: string
  unit: string
  kind: 'energy' | 'reading' | 'activity'
  current: number
  previous: number | null
  changePct: number | null
  /** One value per day, oldest first; null for a day with no data. */
  daily: (number | null)[]
}

export interface ReviewObservation {
  title: string
  detail: string
  tone: 'change' | 'pattern' | 'problem' | 'saving' | 'good'
  facts: string[]
}

export interface ReviewReport {
  id: string
  kind: ReviewKind
  createdAt: string
  from: string
  to: string
  model: string
  headline: string
  summary: string
  observations: ReviewObservation[]
  suggestions: { title: string }[]
  facts: Record<string, ReviewFact>
  factCount: number
  deviceCount: number
}

export interface ReviewStatus {
  configured: boolean
  /** Requests left today at Google, for each model in the order they are tried. */
  quota: { models: { model: string; used: number; limit: number; left: number }[]; left: number; resetsAt: string }
  running: ReviewKind | null
  error: { kind: ReviewKind; message: string; at: string } | null
  next: { week: string; month: string } | null
  latest: Record<ReviewKind, ReviewReport | null>
}

export interface Review {
  status: ReviewStatus | null
  failed: boolean
  /** Why the last tap on "Review now" was refused, in the add-on's words. */
  refused: string | null
  run: (kind: ReviewKind) => Promise<void>
}

const IDLE_POLL_MS = 5 * 60_000
const RUNNING_POLL_MS = 3_000

/** The AI review and its progress: read every few minutes, and every few seconds while one is being written. */
export function useReview(enabled = true): Review {
  const [status, setStatus] = useState<ReviewStatus | null>(null)
  const [failed, setFailed] = useState(false)
  const [refused, setRefused] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const next = await cachedJson<ReviewStatus>('ai-review', 'ai-review', 0, { force: true })
      // An add-on from before the review existed answers with something else.
      if (!next || !next.latest) throw new Error('No review in this add-on')
      setStatus(next)
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [])

  const running = status?.running ?? null
  useEffect(() => {
    if (!enabled) return
    const first = window.setTimeout(() => void load(), 0)
    const timer = window.setInterval(() => void load(), running ? RUNNING_POLL_MS : IDLE_POLL_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [enabled, load, running])

  const run = useCallback(async (kind: ReviewKind) => {
    setRefused(null)
    try {
      const response = await fetch(apiUrl('ai-review/run'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind }), signal: timeoutSignal(15_000),
      })
      if (!response.ok) throw await responseError(response, 'Could not start the review')
    } catch (error) {
      setRefused(error instanceof Error ? error.message : 'Could not start the review')
    }
    await load()
  }, [load])

  return { status, failed, refused, run }
}

const KIND_ORDER: ReviewKind[] = ['week', 'month', 'now']

/** The newest report of any kind. */
export function newestReport(status: ReviewStatus | null): ReviewReport | null {
  const reports = KIND_ORDER.flatMap((kind) => status?.latest[kind] ?? [])
  return reports.sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))[0] ?? null
}

/** `f1`'s change in words: "18% more", or null when there is nothing earlier to compare with. */
export function changeText(fact: ReviewFact): string | null {
  if (fact.changePct === null) return null
  const size = Math.abs(Math.round(fact.changePct))
  if (size === 0) return 'the same'
  if (size >= 1000) return fact.changePct > 0 ? 'far more' : 'far less'
  const more = fact.kind === 'reading' ? 'higher' : 'more'
  const less = fact.kind === 'reading' ? 'lower' : 'less'
  return `${size}% ${fact.changePct > 0 ? more : less}`
}

export function factNumber(value: number): string {
  return value.toLocaleString([], { maximumFractionDigits: Math.abs(value) >= 20 ? 0 : 1 })
}

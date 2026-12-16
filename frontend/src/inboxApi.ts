import { useEffect, useState } from 'react'
import { apiUrl, responseError, timeoutSignal } from './api'

export type InboxSeverity = 'critical' | 'warning' | 'info'

export interface InboxItem {
  id: string
  source: string
  title: string
  message: string
  severity: InboxSeverity
  entityId: string | null
  count: number
  created: string
  updated: string
  doneAt: string | null
  acknowledged: boolean
}

export interface InboxCounts {
  open: number
  critical: number
  /** Open critical items nobody has tapped "Got it" on yet. */
  banner: number
  bannerItems?: InboxItem[]
}

export interface InboxListing {
  open: InboxItem[]
  done: InboxItem[]
  counts: InboxCounts
}

const POLL_MS = 30_000
const TIMEOUT_MS = 10_000

export const severityHeadings: Record<InboxSeverity, string> = {
  critical: 'Needs attention now',
  warning: 'Worth a look',
  info: 'For your information',
}

const sourceLabels: Record<string, string> = {
  'house watch': 'House watch',
  phones: 'Sent to phones',
  devices: 'Devices',
  pet: 'Pet',
  bins: 'Bins',
  rules: 'Rules',
  system: 'Panel',
}

export function sourceLabel(source: string): string {
  return sourceLabels[source] ?? source.charAt(0).toUpperCase() + source.slice(1)
}

/** Open items in severity order, each group newest first. Empty groups are left out. */
export function groupBySeverity(items: InboxItem[]): { severity: InboxSeverity; items: InboxItem[] }[] {
  return (['critical', 'warning', 'info'] as const)
    .map((severity) => ({ severity, items: items.filter((item) => item.severity === severity) }))
    .filter((group) => group.items.length > 0)
}

/** "just now", "12 min", "3 h 5 min", "2 days". */
export function formatSince(iso: string, now: number): string {
  const ms = now - new Date(iso).getTime()
  if (!Number.isFinite(ms) || ms < 60_000) return 'just now'
  const minutes = Math.floor(ms / 60_000)
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return minutes % 60 ? `${hours} h ${minutes % 60} min` : `${hours} h`
  const days = Math.floor(hours / 24)
  return `${days} day${days === 1 ? '' : 's'}`
}

export function formatAgo(iso: string, now: number): string {
  const since = formatSince(iso, now)
  return since === 'just now' ? since : `${since} ago`
}

async function post(path: string): Promise<{ counts: InboxCounts }> {
  const response = await fetch(apiUrl(path), { method: 'POST', signal: timeoutSignal(TIMEOUT_MS) })
  if (!response.ok) throw await responseError(response, 'Could not update the inbox')
  return response.json() as Promise<{ counts: InboxCounts }>
}

export async function fetchInbox(): Promise<InboxListing> {
  const response = await fetch(apiUrl('inbox'), { cache: 'no-store', signal: timeoutSignal(TIMEOUT_MS) })
  if (!response.ok) throw await responseError(response, 'Could not load the inbox')
  return response.json() as Promise<InboxListing>
}

export async function markDone(id: string) {
  await post(`inbox/${encodeURIComponent(id)}/done`)
  refreshInboxCount()
}

export async function markAllDone() {
  await post('inbox/done-all')
  refreshInboxCount()
}

export async function acknowledge(id: string) {
  await post(`inbox/${encodeURIComponent(id)}/ack`)
  refreshInboxCount()
}

// --- One shared poll for the bell and the banner ---------------------------------------------

type Listener = (counts: InboxCounts) => void
let latest: InboxCounts | null = null
const listeners = new Set<Listener>()
let timer: number | undefined
let inflight = false

async function poll() {
  if (inflight) return
  inflight = true
  try {
    const response = await fetch(apiUrl('inbox/count'), { cache: 'no-store', signal: timeoutSignal(TIMEOUT_MS) })
    if (!response.ok) return
    latest = await response.json() as InboxCounts
    listeners.forEach((listener) => listener(latest as InboxCounts))
  } catch {
    // Offline for a moment: keep the last count and try again on the next poll.
  } finally {
    inflight = false
  }
}

/** Re-read the count now, e.g. after marking something done. */
export function refreshInboxCount() {
  void poll()
}

/** Open and critical counts, polled every 30 s while anything on screen uses them. */
export function useInboxCount(): InboxCounts | null {
  const [counts, setCounts] = useState<InboxCounts | null>(latest)
  useEffect(() => {
    listeners.add(setCounts)
    if (listeners.size === 1) {
      void poll()
      timer = window.setInterval(() => void poll(), POLL_MS)
    }
    return () => {
      listeners.delete(setCounts)
      if (listeners.size === 0) window.clearInterval(timer)
    }
  }, [])
  return counts
}

import { useEffect, useState, useSyncExternalStore } from 'react'

/**
 * The panel's unlock state, shared by every request the app makes.
 *
 * The backend decides what needs the PIN (see backend/app/panel_lock.py). When a request comes back
 * `401 {"detail": "pin_required", "area": ...}` the fetch wrapper installed by `installPinFetch`
 * asks for the PIN (the `PinGate` component shows the pad), and once it is entered sends the same
 * request again with the unlock token in `X-Panel-Unlock`. Every call site keeps using plain
 * `fetch`; none of them has to know about the PIN. The token lives only in memory: a reload locks.
 */

export const UNLOCK_HEADER = 'X-Panel-Unlock'

export type PinArea = 'locks' | 'garage' | 'alarm' | 'routines' | 'settings' | 'guest' | 'panel' | 'security'

export interface PanelLockSnapshot {
  token: string | null
  /** Epoch ms when the token stops working; 0 when locked. */
  expiresAt: number
  /** Epoch ms when the token was received. */
  unlockedAt: number
  /** Set while something is waiting for the PIN. */
  request: { area: string } | null
}

let snapshot: PanelLockSnapshot = { token: null, expiresAt: 0, unlockedAt: 0, request: null }
const listeners = new Set<() => void>()
let waiting: { promise: Promise<boolean>; resolve: (ok: boolean) => void } | null = null
let expiryTimer: ReturnType<typeof setTimeout> | undefined

function update(next: Partial<PanelLockSnapshot>) {
  snapshot = { ...snapshot, ...next }
  listeners.forEach((listener) => listener())
}

export function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

export function getSnapshot() {
  return snapshot
}

/** The token while it still works, else null. */
export function currentToken(now = Date.now()): string | null {
  return snapshot.token && now < snapshot.expiresAt ? snapshot.token : null
}

export function setUnlockToken(token: string, expiresInSeconds: number) {
  if (expiryTimer) clearTimeout(expiryTimer)
  const ms = Math.max(0, expiresInSeconds * 1000)
  const now = Date.now()
  update({ token, expiresAt: now + ms, unlockedAt: now })
  expiryTimer = setTimeout(() => update({ token: null, expiresAt: 0 }), ms)
}

/** Forget the token here and void it on the server too. */
export function relock(send: typeof fetch = fetch) {
  if (expiryTimer) clearTimeout(expiryTimer)
  update({ token: null, expiresAt: 0 })
  void send(new URL('api/pin/lock', document.baseURI).toString(), { method: 'POST' }).catch(() => undefined)
}

/** Ask for the PIN. Resolves true once unlocked, false if the pad was cancelled. Shared by concurrent callers. */
export function requestUnlock(area: string): Promise<boolean> {
  if (waiting) return waiting.promise
  let resolve: (ok: boolean) => void = () => undefined
  const promise = new Promise<boolean>((done) => { resolve = done })
  waiting = { promise, resolve }
  update({ request: { area } })
  return promise
}

/** Called by the pad: true after a correct PIN (and `setUnlockToken`), false on Cancel. */
export function finishUnlock(ok: boolean) {
  const pending = waiting
  waiting = null
  update({ request: null })
  pending?.resolve(ok)
}

function requestUrl(input: RequestInfo | URL): URL | null {
  try {
    const raw = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    return new URL(raw, document.baseURI)
  } catch {
    return null
  }
}

/** Only this panel's own API, and never the PIN check itself. */
export function isPanelApi(input: RequestInfo | URL): boolean {
  const url = requestUrl(input)
  if (!url || url.origin !== new URL(document.baseURI).origin) return false
  return /\/api\//.test(url.pathname) && !/\/api\/pin\/verify$/.test(url.pathname)
}

function withToken(input: RequestInfo | URL, init: RequestInit | undefined, token: string | null): RequestInit | undefined {
  if (!token) return init
  const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined))
  headers.set(UNLOCK_HEADER, token)
  return { ...init, headers }
}

async function pinRequiredArea(response: Response): Promise<string | null> {
  if (response.status !== 401) return null
  const body = await response.clone().json().catch(() => null) as { detail?: unknown; area?: unknown } | null
  return body?.detail === 'pin_required' ? String(body.area ?? 'panel') : null
}

/** A fetch that adds the unlock token, and on `pin_required` asks for the PIN and tries once more. */
export function pinFetch(base: typeof fetch): typeof fetch {
  return async (input, init) => {
    if (!isPanelApi(input)) return base(input, init)
    const retryInput = input instanceof Request ? input.clone() : input
    const response = await base(input, withToken(input, init, currentToken()))
    const area = await pinRequiredArea(response)
    if (area === null) return response
    if (!(await requestUnlock(area))) {
      // Cancelled: every caller already shows `detail` from an error body, so say it plainly.
      return new Response(JSON.stringify({ detail: 'Needs the PIN', area }), { status: 401, headers: { 'Content-Type': 'application/json' } })
    }
    return base(retryInput, withToken(retryInput, init, currentToken()))
  }
}

let installed = false

/** Wraps `window.fetch` once, at start-up (main.tsx). */
export function installPinFetch(target: { fetch: typeof fetch } = window) {
  if (installed) return
  installed = true
  target.fetch = pinFetch(target.fetch.bind(target))
}

/** The unlock state, with the seconds left ticking once a second while unlocked. */
export function usePanelLock() {
  const state = useSyncExternalStore(subscribe, getSnapshot, getSnapshot)
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!state.token) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [state.token])
  // `now` only ticks while unlocked, so it can predate the token: never count from before it.
  const secondsLeft = state.token ? Math.max(0, Math.ceil((state.expiresAt - Math.max(now, state.unlockedAt)) / 1000)) : 0
  return { ...state, unlocked: secondsLeft > 0, secondsLeft }
}

/** What the pad says it is for. */
export const AREA_PROMPTS: Record<string, string> = {
  locks: 'Enter the PIN to unlock',
  garage: 'Enter the PIN to open the garage',
  alarm: 'Enter the PIN for the alarm',
  routines: 'Enter the PIN to run this',
  settings: 'Enter the PIN to change settings',
  guest: 'Enter the PIN to leave Guest mode',
  panel: 'The panel is locked. Enter the PIN',
  security: 'Enter the PIN to change security settings',
}

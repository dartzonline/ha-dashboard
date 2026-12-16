import { apiUrl, timeoutSignal } from './api'
import type { PinResult } from './PinPad'
import { setUnlockToken } from './panelLock'

/** Turns the server's refusal of a PIN into words for the pad. */
export async function pinRefusal(response: Response): Promise<PinResult & { ok: false }> {
  const body = await response.json().catch(() => null) as { detail?: string; triesLeft?: number; retryAfter?: number } | null
  if (response.status === 429 || body?.detail === 'locked_out') {
    return { ok: false, message: 'Too many tries.', lockedForSeconds: body?.retryAfter ?? 60 }
  }
  if (response.status === 403 || body?.detail === 'wrong_pin') {
    const left = body?.triesLeft
    return { ok: false, message: left === 1 ? 'Wrong PIN. 1 try left.' : left ? `Wrong PIN. ${left} tries left.` : 'Wrong PIN.' }
  }
  return { ok: false, message: body?.detail ?? `Could not check the PIN (${response.status})` }
}

/** Checks a PIN with the server and, when right, keeps the unlock token for five minutes. */
export async function verifyPin(pin: string): Promise<PinResult> {
  const response = await fetch(apiUrl('pin/verify'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pin }),
    signal: timeoutSignal(15_000),
  })
  if (!response.ok) return pinRefusal(response)
  const data = await response.json() as { token: string; expiresIn: number }
  setUnlockToken(data.token, data.expiresIn)
  return { ok: true }
}

import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { currentToken, finishUnlock, getSnapshot, isPanelApi, pinFetch, relock, requestUnlock, setUnlockToken } from './panelLock'
import { PanelLockButton, PinGate } from './PinGate'
import { PinPad } from './PinPad'

afterEach(() => { cleanup(); relock(vi.fn(async () => new Response('{}')) as unknown as typeof fetch); if (getSnapshot().request) finishUnlock(false) })

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

describe('pinFetch', () => {
  it('only touches the panel API, never the PIN check', () => {
    expect(isPanelApi('api/services/lock/unlock')).toBe(true)
    expect(isPanelApi('/api/pin/verify')).toBe(false)
    expect(isPanelApi('https://example.com/api/x')).toBe(false)
  })

  it('asks for the PIN on pin_required and retries once with the token', async () => {
    const base = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const token = new Headers(init?.headers).get('X-Panel-Unlock')
      return token === 'good' ? json({ ok: true }) : json({ detail: 'pin_required', area: 'locks' }, 401)
    })
    const wrapped = pinFetch(base as unknown as typeof fetch)
    const pending = wrapped('api/services/lock/unlock', { method: 'POST', body: '{}' })
    await vi.waitFor(() => expect(getSnapshot().request).toEqual({ area: 'locks' }))
    setUnlockToken('good', 300)
    finishUnlock(true)
    const response = await pending
    expect(response.status).toBe(200)
    expect(base).toHaveBeenCalledTimes(2)
    expect(currentToken()).toBe('good')
  })

  it('gives back a plain "Needs the PIN" error when the pad is cancelled', async () => {
    const base = vi.fn(async () => json({ detail: 'pin_required', area: 'settings' }, 401))
    const pending = pinFetch(base as unknown as typeof fetch)('api/config', { method: 'PUT' })
    await vi.waitFor(() => expect(getSnapshot().request).not.toBeNull())
    finishUnlock(false)
    const response = await pending
    expect(response.status).toBe(401)
    expect(await response.json()).toEqual({ detail: 'Needs the PIN', area: 'settings' })
    expect(base).toHaveBeenCalledTimes(1)
  })

  it('shares one pad between requests waiting at the same time', async () => {
    const first = requestUnlock('locks')
    const second = requestUnlock('garage')
    expect(first).toBe(second)
    finishUnlock(true)
    await expect(first).resolves.toBe(true)
  })
})

describe('PinPad', () => {
  it('shakes and says how many tries are left on a wrong PIN, then counts down a lockout', async () => {
    const onSubmit = vi.fn()
      .mockResolvedValueOnce({ ok: false, message: 'Wrong PIN. 4 tries left.' })
      .mockResolvedValueOnce({ ok: false, message: 'Too many tries.', lockedForSeconds: 60 })
    render(<PinPad title="Enter the PIN" onSubmit={onSubmit} onCancel={vi.fn()} />)
    for (const digit of '1234') fireEvent.click(screen.getByRole('button', { name: digit }))
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'OK' })) })
    expect(onSubmit).toHaveBeenCalledWith('1234')
    expect(screen.getByRole('status').textContent).toContain('4 tries left')
    for (const digit of '9999') fireEvent.click(screen.getByRole('button', { name: digit }))
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'OK' })) })
    expect(screen.getByRole('status').textContent).toMatch(/Try again in \d+s/)
    expect((screen.getByRole('button', { name: '5' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('needs at least four digits before OK', () => {
    render(<PinPad title="Enter the PIN" onSubmit={vi.fn()} onCancel={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: '1' }))
    expect((screen.getByRole('button', { name: 'OK' }) as HTMLButtonElement).disabled).toBe(true)
  })
})

describe('PinGate and PanelLockButton', () => {
  it('shows the pad when asked and the open padlock once unlocked, which relocks on tap', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json({ token: 't', expiresIn: 300 })))
    render(<><PinGate /><PanelLockButton /></>)
    let unlocked: Promise<boolean> = Promise.resolve(false)
    act(() => { unlocked = requestUnlock('garage') })
    expect(screen.getByText('Enter the PIN to open the garage')).toBeTruthy()
    for (const digit of '2468') fireEvent.click(screen.getByRole('button', { name: digit }))
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'OK' })) })
    await expect(unlocked).resolves.toBe(true)
    const lockButton = screen.getByRole('button', { name: /Unlocked for 5 more minutes/ })
    fireEvent.click(lockButton)
    expect(screen.queryByRole('button', { name: /Unlocked for/ })).toBeNull()
    vi.unstubAllGlobals()
  })
})

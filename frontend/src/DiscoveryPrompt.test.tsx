import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { DiscoveryPrompt } from './DiscoveryPrompt'
import type { PendingDevice } from './useDiscovery'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function device(festive: boolean): PendingDevice {
  return {
    key: 'switch.porch_wreath', entityId: 'switch.porch_wreath', label: 'Porch wreath', sectionId: 'lights',
    kind: 'toggle', icon: 'plug', area: 'Porch', festive, foundAt: 0,
  }
}

const sections = [{ id: 'lights', label: 'Lights', tiles: [] }]

function stubApi(offer: boolean) {
  const calls: { url: string; method: string; body?: string }[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    calls.push({ url, method: init?.method ?? 'GET', body: init?.body as string | undefined })
    if (url.includes('holiday-lights/offer')) return new Response(JSON.stringify({ offer }))
    return new Response(JSON.stringify({ members: [], added: true }))
  }))
  return calls
}

describe('DiscoveryPrompt holiday lights offer', () => {
  it('offers "Add to Holiday lights" after approving a festive device, and adds it', async () => {
    const calls = stubApi(true)
    render(<DiscoveryPrompt pending={[device(true)]} sections={sections} onApprove={async () => {}} onDismiss={async () => {}} onUndo={async () => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Add to dashboard' }))
    const join = await screen.findByRole('button', { name: /Add to Holiday lights/ })
    fireEvent.click(join)
    await screen.findByText(/follow the Holiday lights schedule/)
    const post = calls.find((call) => call.method === 'POST' && call.url.includes('holiday-lights/members'))
    expect(post && JSON.parse(post.body ?? '{}')).toEqual({ entityId: 'switch.porch_wreath', name: 'Porch wreath' })
  })

  it('does not offer it when the server says no (already in the group)', async () => {
    const calls = stubApi(false)
    render(<DiscoveryPrompt pending={[device(true)]} sections={sections} onApprove={async () => {}} onDismiss={async () => {}} onUndo={async () => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Add to dashboard' }))
    await screen.findByText('Added Porch wreath to Lights')
    await waitFor(() => expect(calls.some((call) => call.url.includes('offer'))).toBe(true))
    expect(screen.queryByRole('button', { name: /Add to Holiday lights/ })).toBeNull()
  })

  it('does not ask at all for an ordinary device', async () => {
    const calls = stubApi(true)
    render(<DiscoveryPrompt pending={[device(false)]} sections={sections} onApprove={async () => {}} onDismiss={async () => {}} onUndo={async () => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Add to dashboard' }))
    await screen.findByText('Added Porch wreath to Lights')
    expect(calls).toEqual([])
    expect(screen.queryByRole('button', { name: /Add to Holiday lights/ })).toBeNull()
  })
})

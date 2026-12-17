import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { StableImport } from './StableImport'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  window.localStorage.clear()
})

function stub(version: string) {
  const calls: { url: string; method: string; body?: string }[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    calls.push({ url, method: init?.method ?? 'GET', body: init?.body as string | undefined })
    if (url.includes('about')) return new Response(JSON.stringify({ version }))
    return new Response(JSON.stringify({ source: 'http://192.168.1.87:8000', imported: ['Guest Wi-Fi', 'Quick links'], skipped: [] }))
  }))
  return calls
}

describe('StableImport', () => {
  it('copies settings from the stable panel on a preview build', async () => {
    const calls = stub('2.0.0-alpha.10')
    render(<StableImport />)
    fireEvent.click(await screen.findByRole('button', { name: 'Copy settings' }))
    expect(await screen.findByText(/Copied 2 from http:\/\/192.168.1.87:8000: Guest Wi-Fi, Quick links/)).toBeTruthy()
    const post = calls.find((call) => call.method === 'POST')
    expect(post?.url).toMatch(/api\/import\/stable$/)
    expect(JSON.parse(post?.body ?? '{}').source).toMatch(/^http:\/\/.+:8000$/)
  })

  it('stays out of the way on a stable release, and once hidden', async () => {
    stub('2.0.0')
    const { unmount } = render(<StableImport />)
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(screen.queryByRole('button', { name: 'Copy settings' })).toBeNull()
    unmount()
    stub('2.0.0-alpha.10')
    window.localStorage.setItem('home-panel-stable-import-dismissed', '1')
    render(<StableImport />)
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(screen.queryByRole('button', { name: 'Copy settings' })).toBeNull()
  })
})

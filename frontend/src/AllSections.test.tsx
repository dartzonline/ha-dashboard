import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { dashboardSections } from './dashboardConfig'

// Every page of the default layout, rendered in the 2.0 shell: the heading shows, the rail marks
// the right place, and nothing throws. Network calls answer with empty data.
vi.mock('./useHomeAssistant', () => ({ useHomeAssistant: () => ({ entities: new Map(), health: { home_assistant: { configured: true, connected: true } }, loading: false, error: null, callService: vi.fn(), runNightMode: vi.fn(), connection: 'live', lastMessageAt: null, authFailed: false }) }))
vi.mock('./useAutoDim', () => ({ useAutoDim: () => '' }))
vi.mock('./useSparkline', () => ({ useSparkline: () => [] }))
vi.mock('./photoLibrary', () => ({ usePhotoLibrary: () => [] }))
vi.mock('./PhotoBackdrop', () => ({ PhotoBackdrop: () => null }))

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })))
  window.sessionStorage.setItem('hc.rotationHeld', '1')
  window.localStorage.clear()
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('every section in the 2.0 shell', () => {
  it.each(dashboardSections.map((section) => [section.id, section.label]))('renders %s', async (id, label) => {
    window.history.replaceState(null, '', `/#/${id}`)
    render(<App />)
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 50)) })
    expect(screen.getByRole('heading', { level: 1, name: label })).toBeTruthy()
    // Home's first screen is the launcher, which sits above the (then empty) device slide.
    const content = id === 'home' ? document.querySelectorAll('.home-launcher').length : document.querySelector('.page-slide')?.childElementCount
    expect(content).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'All sections' })).toBeTruthy()
  })
})

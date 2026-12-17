import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { fallVisitors } from './FallScene'
import { holidayVisitors } from './HolidayScene'
import { defaultTheme, readTheme, THEME_STORAGE_KEY } from './theme'

const fixtures = vi.hoisted(() => ({
  callService: vi.fn(),
  save: vi.fn(),
  ready: true,
  entities: new Map(),
  morning: { brief: null as unknown, failed: false, reload: () => {} },
  reminders: { bins: null as unknown, markBinsOut: vi.fn() },
  sections: [
    { id: 'morning', label: 'Morning', tiles: [] },
    { id: 'home', label: 'Home', tiles: [
      { entityId: 'light.kitchen', label: 'Kitchen', kind: 'toggle', icon: 'light' },
      { entityId: 'light.hall', label: 'Hall', kind: 'toggle', icon: 'light' },
    ] },
    { id: 'climate', label: 'Climate', tiles: [] },
    { id: 'security', label: 'Security', tiles: [] },
  ],
}))
vi.mock('./useHomeAssistant', () => ({ useHomeAssistant: () => ({ entities: fixtures.entities, health: { home_assistant: { configured: true, connected: true } }, loading: false, error: null, callService: fixtures.callService, runNightMode: vi.fn(), connection: 'live', lastMessageAt: null, authFailed: false }) }))
vi.mock('./useDashboardConfig', () => ({ editableSectionIds: new Set(['home', 'climate', 'security']), useDashboardConfig: () => ({ sections: fixtures.sections, nightModeIndoorLights: [], energyRatePerKwh: .15, lightAutoOff: { minutes: 240, excludedIds: [] }, saveLightAutoOff: vi.fn(), customized: false, ready: fixtures.ready, error: null, save: fixtures.save, saveEnergyRate: vi.fn(), reset: vi.fn() }) }))
vi.mock('./useEntityDiscovery', () => ({ useEntityDiscovery: () => ({ proposals: [], needsReview: [], loading: false }) }))
vi.mock('./useInsights', () => ({ useInsights: () => ({ series: {}, loading: false }) }))
vi.mock('./useAutoDim', () => ({ useAutoDim: () => '' }))
vi.mock('./useSparkline', () => ({ useSparkline: () => [] }))
vi.mock('./photoLibrary', () => ({ usePhotoLibrary: () => [] }))
vi.mock('./PhotoBackdrop', () => ({ PhotoBackdrop: () => null }))
vi.mock('./TrackedAircraftBadge', () => ({ TrackedAircraftBadge: () => null }))
vi.mock('./ConnectionStatus', () => ({ ConnectionStatus: () => null }))
vi.mock('./useReminders', () => ({ useReminders: () => fixtures.reminders }))
vi.mock('./useMorningBrief', async (original) => ({ ...(await original<typeof import('./useMorningBrief')>()), useMorningBrief: () => fixtures.morning }))

// Settings and the seasonal effects load on first use (React.lazy). Load them once here, through
// the real UI, so the tests below can check what they do without each waiting for the download.
beforeAll(async () => {
  const { container } = render(<App />)
  fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
  fireEvent.click(screen.getByRole('button', { name: 'Settings' }))
  await screen.findByRole('radio', { name: 'Halloween' }, { timeout: 10_000 })
  await waitFor(() => expect(container.querySelector('.seasonal-effects')).not.toBeNull(), { timeout: 10_000 })
  cleanup()
  window.localStorage.clear()
})

// Mid-June, outside every season, so a chosen palette shows as chosen unless a test moves the date.
beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date(2026, 5, 15, 12)); window.history.replaceState(null, '', '/#/home'); window.sessionStorage.clear(); window.localStorage.clear(); fixtures.callService.mockClear(); fixtures.save.mockClear(); fixtures.ready = true; fixtures.morning = { brief: null, failed: false, reload: () => {} }; fixtures.reminders = { bins: null, markBinsOut: vi.fn(async () => {}) } })
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers() })

describe('dashboard shell', () => {
  it('toggles seasonal decorations without changing the selected palette', () => {
    const { container } = render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Halloween' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Seasonal effects' }))
    expect(readTheme()).toEqual({ ...defaultTheme, palette: 'halloween', effects: false })
    expect(document.documentElement.dataset.themeEffects).toBe('off')
    expect(container.querySelector('.seasonal-effects')?.getAttribute('aria-hidden')).toBe('true')
    expect(container.querySelectorAll('.haunted-lantern')).toHaveLength(2)
    const visitor = container.querySelector('.haunted-visitor') as HTMLElement
    expect(visitor.style.left).toBe('78%')
    expect(visitor.dataset.apparition).toBe('jack-o-lantern')
    expect(container.querySelectorAll('.seasonal-halloween .border-ghost')).toHaveLength(12)
    for (const edge of ['left', 'right', 'top', 'bottom']) {
      expect(container.querySelectorAll(`.seasonal-halloween [data-edge="${edge}"]`)).toHaveLength(3)
    }
    expect(container.querySelectorAll('.seasonal-halloween .seasonal-particle img')).toHaveLength(0)
    vi.spyOn(Math, 'random').mockReturnValue(0)
    const topGhost = container.querySelector('.ghost-edge-top') as HTMLElement
    fireEvent(topGhost, new Event('webkitAnimationIteration', { bubbles: true }))
    expect(topGhost.style.getPropertyValue('--ghost-offset')).toBe('0px')
    const photoNames = ['shining-axe', 'halloween-knife', 'pennywise', 'red-balloon', 'scooby-doo', 'harry-potter-wand', 'beetlejuice']
    const drawnNames = ['ghost', 'skull', 'black-cat']
    for (const name of [...photoNames, ...drawnNames]) {
      fireEvent(visitor, new Event('webkitAnimationIteration', { bubbles: true }))
      expect(visitor.dataset.apparition).toBe(name)
      expect(container.querySelectorAll('.haunted-visitor')).toHaveLength(1)
      expect(parseFloat(visitor.style.left)).toBeGreaterThanOrEqual(62)
      expect(parseFloat(visitor.style.left)).toBeLessThanOrEqual(86)
      expect(parseFloat(visitor.style.top)).toBeGreaterThanOrEqual(72)
      expect(parseFloat(visitor.style.top)).toBeLessThanOrEqual(85)
      if (drawnNames.includes(name)) {
        expect(visitor.querySelector('svg.haunted-icon')).toBeTruthy()
        expect(visitor.querySelector('img')).toBeNull()
      } else {
        expect(visitor.querySelector('img')?.getAttribute('src')).toContain(`/seasonal/${name}.webp`)
        expect(visitor.querySelector('svg')).toBeNull()
      }
      fireEvent(visitor, new Event('webkitAnimationIteration', { bubbles: true }))
      expect(visitor.dataset.apparition).toBe('jack-o-lantern')
      expect(visitor.querySelector('.haunted-pumpkin')).toBeTruthy()
      expect(visitor.querySelector('img')).toBeNull()
    }
    expect(fixtures.callService).not.toHaveBeenCalled()
  })

  it('shows snowfall, string lights, a sleigh and a rotating visitor in the Holidays palette', () => {
    const { container } = render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Change with the seasons' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Holidays' }))
    expect(document.documentElement.dataset.themePalette).toBe('holidays')
    expect(container.querySelectorAll('.seasonal-holidays .snowflake').length).toBeGreaterThanOrEqual(40)
    expect(container.querySelectorAll('.seasonal-holidays .snowflake-big').length).toBeGreaterThan(0)
    expect(container.querySelectorAll('.seasonal-holidays .holiday-bulb').length).toBeGreaterThanOrEqual(16)
    expect(container.querySelector('.seasonal-holidays .holiday-sleigh svg')).toBeTruthy()
    const visitor = container.querySelector('.holiday-visitor') as HTMLElement
    const seen = [visitor.dataset.visitor]
    for (let step = 0; step < holidayVisitors.length - 1; step += 1) {
      fireEvent(visitor, new Event('webkitAnimationIteration', { bubbles: true }))
      seen.push(visitor.dataset.visitor)
      expect(visitor.firstElementChild).toBeTruthy()
    }
    expect(seen).toEqual([...holidayVisitors])
    expect(fixtures.callService).not.toHaveBeenCalled()
  })

  it('drops leaves, flies geese and rotates fall visitors that pop when tapped', () => {
    const { container } = render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Change with the seasons' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Fall' }))
    expect(document.documentElement.dataset.themePalette).toBe('fall')
    expect(container.querySelectorAll('.seasonal-fall .leaf').length).toBeGreaterThanOrEqual(26)
    expect(container.querySelector('.seasonal-fall .fall-geese svg')).toBeTruthy()
    expect(container.querySelectorAll('.seasonal-fall .fall-pile svg').length).toBeGreaterThan(0)
    const visitor = container.querySelector('.fall-visitor') as HTMLElement
    const seen = [visitor.dataset.visitor]
    for (let step = 0; step < fallVisitors.length - 1; step += 1) {
      fireEvent(visitor, new Event('webkitAnimationIteration', { bubbles: true }))
      seen.push(visitor.dataset.visitor)
    }
    expect(seen).toEqual([...fallVisitors])
    fireEvent.click(visitor)
    expect(visitor.classList.contains('is-popped')).toBe(true)
    expect(container.querySelector('.seasonal-fall .seasonal-burst.burst-leaf')).toBeTruthy()
    fireEvent(visitor, new Event('webkitAnimationIteration', { bubbles: true }))
    expect(visitor.classList.contains('is-popped')).toBe(false)
    expect(fixtures.callService).not.toHaveBeenCalled()
  })

  it('ignores animation events from the art inside a visitor', () => {
    const { container } = render(<App />)
    const visitor = container.querySelector('.holiday-visitor') as HTMLElement
    const before = visitor.dataset.visitor
    const child = visitor.firstElementChild as Element
    fireEvent(child, new Event('webkitAnimationIteration', { bubbles: true }))
    expect(visitor.dataset.visitor).toBe(before)
  })

  it('counts down to Christmas from December and follows the season until turned off', () => {
    vi.setSystemTime(new Date(2026, 11, 13, 12))
    render(<App />)
    expect(screen.getByText('12 sleeps to Christmas')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Arctic' }))
    expect(document.documentElement.dataset.themePalette).toBe('holidays')
    expect(screen.getByText(/Showing Holidays for now/)).toBeTruthy()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Change with the seasons' }))
    expect(document.documentElement.dataset.themePalette).toBe('arctic')
    expect(readTheme().autoSeason).toBe(false)
  })

  it('shows no Christmas countdown in November', () => {
    vi.setSystemTime(new Date(2026, 10, 20, 12))
    render(<App />)
    expect(screen.queryByText(/sleeps to Christmas/)).toBeNull()
  })

  it('raises forecast warnings on Home and opens the morning brief from them', async () => {
    const { morningBrief } = await import('./morningBrief.fixture')
    fixtures.morning = { brief: morningBrief(), failed: false, reload: () => {} }
    render(<App />)
    const headsUp = screen.getByRole('status', { name: 'Forecast heads-up' })
    expect(within(headsUp).getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Windy today: gusts to 40 mph around 3 pm', 'Heavy snow tomorrow: 4 in',
    ])
    fireEvent.click(within(headsUp).getByRole('button', { name: 'Heavy snow tomorrow: 4 in' }))
    expect(screen.getByRole('tab', { name: 'Ahead', selected: true })).toBeTruthy()
    expect(screen.getByText('Tomorrow')).toBeTruthy()
    expect(fixtures.callService).not.toHaveBeenCalled()
  })

  it('reminds about bin night on every page and stops when the bins are out', () => {
    fixtures.reminders.bins = {
      enabled: true, pickupDate: '2026-06-18', pickupLabel: 'Tomorrow', kinds: ['trash'], done: false, phase: 'evening', slot: 2,
      title: 'Trash out tonight', message: 'Trash pickup is tomorrow morning. Take the trash bins to the curb.',
    }
    render(<App />)
    // The banner stays up; the toast is the half-hourly nudge.
    const banner = document.querySelector('.bin-banner') as HTMLElement
    expect(within(banner).getByText('Trash out tonight')).toBeTruthy()
    expect(within(banner).getByText(/Take the trash bins to the curb/)).toBeTruthy()
    expect(document.querySelector('.alert-stack')?.textContent).toContain('Trash out tonight')
    fireEvent.click(within(banner).getByRole('button', { name: 'Bins are out' }))
    expect(fixtures.reminders.markBinsOut).toHaveBeenCalledWith('2026-06-18')
    expect(fixtures.callService).not.toHaveBeenCalled()
  })

  it('opens the share sheet from the top-left button and closes it when the outside is tapped', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: string) => new Response(JSON.stringify(String(input).includes('links')
      ? { links: [{ label: 'Plex', url: 'http://192.168.1.50:32400/web' }] }
      : { configured: true, ssid: 'HomeNet', password: 'correct horse', security: 'WPA', hidden: false }))))
    const { container } = render(<App />)
    const button = screen.getByRole('button', { name: 'Share Wi-Fi and links' })
    // It sits beside the menu button in the top-left, not in the right-hand utilities.
    expect(button.closest('.page-title')).not.toBeNull()
    expect(button.closest('.topbar-utilities')).toBeNull()
    fireEvent.click(button)
    expect(await screen.findByRole('img', { name: 'QR code to join HomeNet' })).toBeTruthy()
    expect(screen.getByRole('img', { name: 'QR code to open Plex' })).toBeTruthy()
    expect(screen.queryByText('correct horse')).toBeNull()
    fireEvent.click(container.querySelector('.detail-backdrop') as HTMLElement)
    expect(screen.queryByRole('dialog', { name: 'Share' })).toBeNull()
    vi.unstubAllGlobals()
  })

  it('saves theme choices offline without enabling layout saves or calling devices', () => {
    fixtures.ready = false
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Modern' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Arctic' }))
    expect(readTheme()).toEqual({ style: 'modern', palette: 'arctic' })
    expect(screen.getByText('Saved on this device.')).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Dashboard tiles' }))
    expect((screen.getByRole('button', { name: 'Waiting for saved layout…' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(screen.getByRole('tab', { name: 'Theme' }))
    fireEvent.click(screen.getByRole('button', { name: 'Reset theme' }))
    expect(readTheme()).toEqual(defaultTheme)
    expect(fixtures.save).not.toHaveBeenCalled()
    expect(fixtures.callService).not.toHaveBeenCalled()
  })

  it('restores saved radio selections when settings opens', () => {
    localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify({ style: 'retro', palette: 'ember' }))
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
    fireEvent.click(screen.getByRole('button', { name: 'Settings' }))
    expect((screen.getByRole('radio', { name: 'Retro' }) as HTMLInputElement).checked).toBe(true)
    expect((screen.getByRole('radio', { name: 'Ember' }) as HTMLInputElement).checked).toBe(true)
  })

  it('filters labels and entity IDs, handles empty results, and clears search', () => {
    render(<App />)
    // Home's devices are its third screen, after the launcher and the controls.
    fireEvent.click(screen.getByRole('tab', { name: 'Devices' }))
    const search = screen.getByRole('searchbox')
    fireEvent.change(search, { target: { value: 'KITCHEN' } })
    expect(screen.getByRole('button', { name: 'Open Kitchen details' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Open Hall details' })).toBeNull()
    fireEvent.change(search, { target: { value: 'light.hall' } })
    expect(screen.getByRole('button', { name: 'Open Hall details' })).toBeTruthy()
    fireEvent.change(search, { target: { value: 'missing' } })
    expect(screen.getByText('No matching devices')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Clear device search' }))
    expect(screen.getAllByRole('button', { name: /^Open .+ details$/ })).toHaveLength(2)
    expect(fixtures.callService).not.toHaveBeenCalled()
  })

  it('isolates the drawer and restores focus after Escape', () => {
    const { container } = render(<App />)
    const opener = screen.getByRole('button', { name: 'All sections' })
    opener.focus()
    fireEvent.click(opener)
    const drawer = screen.getByRole('dialog', { name: 'All sections' })
    expect(within(drawer).getByRole('button', { name: 'Climate' })).toBeTruthy()
    expect(container.querySelector('main')?.hasAttribute('inert')).toBe(true)
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(container.querySelector('main')?.hasAttribute('inert')).toBe(false)
    expect(document.activeElement).toBe(opener)
  })

  it('resets search when navigating through primary destinations', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Devices' }))
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'kitchen' } })
    fireEvent.click(screen.getByRole('button', { name: 'All sections' }))
    const drawer = screen.getByRole('dialog', { name: 'All sections' })
    fireEvent.click(within(drawer).getByRole('button', { name: 'Climate' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Climate' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Home' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Devices' }))
    expect((screen.getByRole('searchbox') as HTMLInputElement).value).toBe('')
    expect(screen.getAllByRole('button', { name: /^Open .+ details$/ })).toHaveLength(2)
    expect(fixtures.callService).not.toHaveBeenCalled()
  })
})
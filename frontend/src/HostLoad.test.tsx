import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { HostLoad } from './HostLoad'
import { level, sizeLabel, upLabel, type Machine } from './hostLoadWords'

const machine: Machine = { id: 'ha', name: 'Home Assistant', cpu: 93, memory: { used: 6 * 1024 ** 3, total: 8 * 1024 ** 3, percent: 75 }, cores: 4, load: [3.9, 2, 1], uptime: 90_000, disk: null, top: [], history: [], error: null }
const serve = (machines: Machine[]) => vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ machines }))))
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('says the load in words and opens the details on a tap', async () => {
  serve([machine])
  render(<HostLoad />)
  await act(async () => {})
  fireEvent.click(screen.getByRole('button', { name: /processor 93%, memory 75%/ }))
  expect(screen.getByRole('dialog').textContent).toContain('Struggling')
  expect(screen.getByText('6.0 GB of 8.0 GB')).toBeTruthy()
})

it('shows nothing without a reading', async () => {
  serve([{ ...machine, error: 'Glances is not answering' }])
  const { container } = render(<HostLoad />)
  await act(async () => {})
  expect(container.textContent).toBe('')
})

it('words sizes, time and levels', () => {
  expect([level(20), level(80), level(95), level(null)]).toEqual(['calm', 'busy', 'full', 'calm'])
  expect([sizeLabel(2 * 1024 ** 4), upLabel(90_000), upLabel(300)]).toEqual(['2.0 TB', '1 day 1 h', '5 min'])
})

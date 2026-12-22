import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { ReviewTeaser } from './ReviewTeaser'
import { ReviewView } from './ReviewView'
import { changeText, type Review, type ReviewReport, type ReviewStatus } from './useReview'

const report: ReviewReport = {
  id: 'r1', kind: 'week', createdAt: '2026-12-20T18:00:00-06:00', from: '2026-12-13', to: '2026-12-19', model: 'gemini', headline: 'A quieter week for power',
  summary: 'Electricity fell.', factCount: 40, deviceCount: 100,
  observations: [{ title: 'Power fell', detail: 'Warmer days helped.', tone: 'good', facts: ['f1'] }],
  suggestions: [{ title: 'Keep the setting' }],
  facts: { f1: { id: 'f1', name: 'Whole-home electricity', measure: 'used', unit: 'kWh', kind: 'energy', current: 31.2, previous: 40, changePct: -22, daily: [40, 41, 39, 31, 30, 32] } },
}
const status = (extra: Partial<ReviewStatus> = {}): ReviewStatus => ({
  configured: true, quota: { models: [{ model: 'gemini-3.8-flash', used: 20, limit: 20, left: 0 }, { model: 'gemini-helium', used: 2, limit: 20, left: 18 }], left: 18, resetsAt: '2026-12-22T02:00:00-06:00' }, running: null, error: null, next: { week: '2026-12-27T18:00:00-06:00', month: '2027-01-01T18:00:00-06:00' },
  latest: { week: report, month: null, now: null }, ...extra,
})
const review = (value: ReviewStatus, run = vi.fn(async () => {})): Review => ({ status: value, failed: false, refused: null, run })
const show = (value: Review, slide = 0) => render(<ReviewView review={value} slide={slide} onSelectSlide={() => {}} />)

it('charts the main finding, and a tapped day gives its own value', () => {
  show(review(status()))
  expect(screen.getByText('18 requests left today')).toBeTruthy()
  expect(screen.getByText('22% less')).toBeTruthy()
  expect(screen.getByText('Last week 40')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /Fri, Dec 18: 30 kWh/ }))
  expect(screen.getByRole('button', { name: /Fri, Dec 18/ }).textContent).toBe('30')
  expect(screen.getByRole('heading', { name: 'A quieter week for power' })).toBeTruthy()
})

it('runs the kind of review the tab shows', () => {
  const run = vi.fn(async () => {})
  show(review(status(), run), 2)
  fireEvent.click(screen.getByRole('button', { name: 'Look at everything now' }))
  expect(run).toHaveBeenCalledWith('now')
})

it('cannot start a second review while one is being written', () => {
  show(review(status({ running: 'month' })))
  expect(screen.getByRole('button', { name: 'Another review is running' })).toHaveProperty('disabled', true)
})

it('explains the key when there is none, and shows a failure when there is one', () => {
  const { unmount } = show(review(status({ configured: false, next: null, latest: { week: null, month: null, now: null } })))
  expect(screen.getByText('gemini_api_key')).toBeTruthy()
  unmount()
  show(review(status({ error: { kind: 'week', message: 'The Gemini key has reached its limit for now.', at: '' } })))
  expect(screen.getByRole('alert').textContent).toContain('reached its limit')
})

it('words a reading as higher or lower, and says nothing without an earlier period', () => {
  expect(changeText({ ...report.facts.f1, kind: 'reading', changePct: 6 })).toBe('6% higher')
  expect(changeText({ ...report.facts.f1, changePct: null })).toBeNull()
})

it('gives Home the headline', () => {
  const open = vi.fn()
  render(<ReviewTeaser review={status()} onOpen={open} />)
  fireEvent.click(screen.getByRole('button', { name: /A quieter week for power/ }))
  expect(open).toHaveBeenCalled()
})

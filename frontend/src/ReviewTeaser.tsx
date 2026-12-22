import { ChevronRight, NotebookText } from 'lucide-react'
import { newestReport, type ReviewStatus } from './useReview'

const SPAN = { week: 'The past week', month: 'The past month', now: 'Latest look' }

/** Home's line from the AI review: the one thing worth knowing, and the way to the rest. */
export function ReviewTeaser({ review, onOpen }: { review: ReviewStatus | null; onOpen: () => void }) {
  const report = newestReport(review)
  const label = report ? `House review · ${SPAN[report.kind]}` : 'House review'
  const headline = review?.running && !report ? 'Reading through the week…'
    : report?.headline ?? (review?.configured === false ? 'Get a weekly read of your home' : 'Your first review is on its way')
  const detail = report?.summary ?? (review?.configured === false
    ? 'Add a Gemini API key to have the panel look for patterns each week.'
    : 'It is written every week, or whenever you ask.')
  return (
    <button type="button" className="review-teaser" onClick={onOpen}>
      <span className="glance-label"><NotebookText size={18} aria-hidden="true" />{label}</span>
      <strong>{headline}</strong>
      <span className="review-teaser-detail">{detail}</span>
      <ChevronRight className="review-teaser-go" size={20} aria-hidden="true" />
    </button>
  )
}

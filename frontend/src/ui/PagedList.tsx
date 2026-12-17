import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { rowsThatFit } from './paging'
import { useMediaQuery } from './useMediaQuery'
import './PagedList.css'

/** Room kept under a list for its page buttons when it does not fit in one screen. */
const NAV_PX = 48

interface PagedListProps<T> {
  items: readonly T[]
  render: (item: T) => ReactNode
  /** Classes for the list itself (`ul`), which keeps its own look. */
  className?: string
  /** Names the list for screen readers and its page buttons ("Devices offline"). */
  label: string
}

/**
 * A list on a wall-panel page. When it is longer than the space it was given it shows as many
 * whole rows as fit, with page buttons underneath, instead of scrolling or cutting a row in
 * half. On a phone the page scrolls with the body, so the whole list is shown there.
 */
export function PagedList<T>({ items, render, className = '', label }: PagedListProps<T>) {
  const wall = useMediaQuery('(min-width: 761px)')
  const box = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLUListElement>(null)
  // null while measuring: every row is drawn so their heights can be read.
  const [perPage, setPerPage] = useState<number | null>(null)
  const [page, setPage] = useState(0)

  // Remeasure from scratch when the rows or the room for them change.
  useLayoutEffect(() => {
    if (!wall) return
    const element = box.current
    if (!element || typeof ResizeObserver === 'undefined') return
    let lastHeight = element.clientHeight
    const observer = new ResizeObserver(() => {
      if (Math.abs(element.clientHeight - lastHeight) < 2) return
      lastHeight = element.clientHeight
      setPerPage(null)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [wall])

  const [measuredFor, setMeasuredFor] = useState(items.length)
  if (measuredFor !== items.length) {
    setMeasuredFor(items.length)
    setPerPage(null)
  }

  useLayoutEffect(() => {
    if (!wall || perPage !== null) return
    const element = box.current
    const ul = list.current
    if (!element || !ul) return
    const height = element.clientHeight
    // jsdom (tests) lays nothing out: show everything.
    if (!height) return setPerPage(Number.POSITIVE_INFINITY)
    const top = ul.getBoundingClientRect().top
    const rows = Array.from(ul.children).map((child) => {
      const rect = child.getBoundingClientRect()
      return [rect.top - top, rect.bottom - top] as [number, number]
    })
    const listPad = Number.parseFloat(getComputedStyle(ul).paddingBottom) || 0
    const all = rows.length ? rows[rows.length - 1][1] + listPad : 0
    if (all <= height + 1) return setPerPage(Number.POSITIVE_INFINITY)
    setPerPage(rowsThatFit(rows, height - NAV_PX - listPad))
  }, [wall, perPage, items.length])

  const size = !wall || perPage === null ? Number.POSITIVE_INFINITY : perPage
  const pages = Number.isFinite(size) ? Math.max(1, Math.ceil(items.length / size)) : 1
  const current = Math.min(page, pages - 1)
  const shown = Number.isFinite(size) ? items.slice(current * size, current * size + size) : items

  return (
    <div className={`paged-list ${wall ? 'is-wall' : ''}`.trim()} ref={box}>
      <ul ref={list} className={className} aria-label={label}>
        {shown.map(render)}
      </ul>
      {pages > 1 && (
        <div className="paged-list-nav">
          <button type="button" className="glass-pill" onClick={() => setPage(Math.max(0, current - 1))} disabled={current === 0} aria-label={`Previous ${label.toLowerCase()}`}>
            <ChevronLeft aria-hidden="true" />
          </button>
          <span aria-live="polite">{current + 1} of {pages}</span>
          <button type="button" className="glass-pill" onClick={() => setPage(Math.min(pages - 1, current + 1))} disabled={current >= pages - 1} aria-label={`More ${label.toLowerCase()}`}>
            <ChevronRight aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  )
}

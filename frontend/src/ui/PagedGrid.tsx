import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { pageItems, tilesPerPage } from './paging'
import { useMediaQuery } from './useMediaQuery'

interface PagedGridProps<T> {
  items: readonly T[]
  page: number
  /** Told how many screens the items need whenever that changes, so the pager and rotation can follow. */
  onPageCount: (count: number) => void
  render: (item: T) => ReactNode
  className?: string
  /** The shortest a row may be, in px; pages of simple tiles fit more. */
  minRow?: number
}

/**
 * The device grid of a wall-panel page. Instead of growing past the bottom of the screen (and
 * needing a scroll), it measures the height it was given, works out how many rows of readable
 * tiles fit, and shows one screen of them; the page puts a pager below for the rest. On a phone
 * the page scrolls with the body as before, so everything is shown at once there.
 */
export function PagedGrid<T>({ items, page, onPageCount, render, className = '', minRow }: PagedGridProps<T>) {
  const wall = useMediaQuery('(min-width: 761px)')
  const ref = useRef<HTMLDivElement>(null)
  // Tiles per screen and the column count they were worked out for (infinite: no paging).
  const [fit, setFit] = useState({ perPage: Number.POSITIVE_INFINITY, columns: 1 })
  const perPage = fit.perPage

  useLayoutEffect(() => {
    const grid = ref.current
    if (!wall || !grid) {
      setFit({ perPage: Number.POSITIVE_INFINITY, columns: 1 })
      return
    }
    const measure = () => {
      const style = getComputedStyle(grid)
      const columns = style.gridTemplateColumns.split(' ').filter(Boolean).length
      const gap = Number.parseFloat(style.rowGap) || 0
      // jsdom (tests) lays nothing out: keep everything on one screen there.
      if (!grid.clientHeight) return setFit({ perPage: Number.POSITIVE_INFINITY, columns: 1 })
      const next = { perPage: tilesPerPage(grid.clientHeight, columns, gap, minRow), columns: Math.max(1, columns) }
      setFit((current) => (current.perPage === next.perPage && current.columns === next.columns ? current : next))
    }
    measure()
    const observer = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(measure)
    observer?.observe(grid)
    return () => observer?.disconnect()
  }, [wall, minRow])

  const pages = Number.isFinite(perPage) ? pageItems(items, perPage) : [[...items]]
  const shown = pages[Math.min(Math.max(0, page), pages.length - 1)]
  const fitRows = Math.max(1, Math.round(perPage / fit.columns))
  // A section that fits on one screen may use up to twice the usual row, so it does not leave half
  // the wall empty; the screens of a longer one all keep the same row.
  const rows = !Number.isFinite(perPage) ? undefined
    : pages.length > 1 ? fitRows
      : Math.min(fitRows, Math.max(Math.ceil(items.length / fit.columns), Math.ceil(fitRows / 2)))

  useEffect(() => { onPageCount(pages.length) }, [pages.length, onPageCount])

  return (
    <div
      ref={ref}
      className={`entity-grid is-paged ${rows && rows < fitRows ? 'is-roomy ' : ''}${className}`.trim()}
      style={rows ? { gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))` } : undefined}
    >
      {shown.map(render)}
    </div>
  )
}

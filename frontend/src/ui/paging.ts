/** Pure arithmetic behind PagedGrid and PagedList, kept apart so it can be tested on its own. */

/** A tile is never drawn shorter than this on a wall panel (matches `.entity-tile` min-height). */
export const MIN_TILE_ROW_PX = 136
/** A page of nothing but switches has one line per tile, so its rows can be closer. */
export const COMPACT_ROW_PX = 76

/**
 * How many tiles fit on one screen: whole rows of `minRow` in the height the grid was given,
 * times its column count. Never less than one row, so a very short panel still shows something.
 */
export function tilesPerPage(height: number, columns: number, gap: number, minRow = MIN_TILE_ROW_PX): number {
  const cols = Math.max(1, Math.floor(columns))
  const rows = Math.max(1, Math.floor((Math.max(0, height) + gap) / (minRow + gap)))
  return rows * cols
}

/** Splits `items` into screens of `perPage`; always at least one (possibly empty) screen. */
export function pageItems<T>(items: readonly T[], perPage: number): T[][] {
  const size = Math.max(1, Math.floor(perPage))
  const pages: T[][] = []
  for (let start = 0; start < items.length; start += size) pages.push(items.slice(start, start + size))
  return pages.length ? pages : [[]]
}

/**
 * How many of the first rows fit in `height`: a row counts only if all of it is visible. Rows
 * are given as [top, bottom] offsets from the top of the list. At least one, so a list never
 * shows nothing.
 */
export function rowsThatFit(rows: readonly [number, number][], height: number): number {
  let count = 0
  for (const [, bottom] of rows) {
    if (bottom > height + 1) break
    count += 1
  }
  return Math.max(1, count)
}

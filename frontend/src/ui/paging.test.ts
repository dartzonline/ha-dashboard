import { describe, expect, it } from 'vitest'
import { pageItems, rowsThatFit, tilesPerPage } from './paging'

describe('tilesPerPage', () => {
  it('fits whole rows of readable tiles in the height given', () => {
    // 1280x800 with a notice showing: about 395 px left, 15 px gaps, three columns.
    expect(tilesPerPage(395, 3, 15)).toBe(6)
    // The same page without the notice has room for a third row.
    expect(tilesPerPage(470, 3, 15)).toBe(9)
  })

  it('always shows at least one row', () => {
    expect(tilesPerPage(40, 3, 15)).toBe(3)
    expect(tilesPerPage(0, 0, 0)).toBe(1)
  })
})

describe('pageItems', () => {
  it('splits into screens, the last one short', () => {
    expect(pageItems([1, 2, 3, 4, 5, 6, 7], 3)).toEqual([[1, 2, 3], [4, 5, 6], [7]])
  })

  it('keeps one empty screen for an empty list', () => {
    expect(pageItems([], 6)).toEqual([[]])
  })
})

describe('rowsThatFit', () => {
  it('counts only rows that are wholly visible', () => {
    const rows: [number, number][] = [[0, 50], [50, 100], [100, 150], [150, 200]]
    expect(rowsThatFit(rows, 160)).toBe(3)
    expect(rowsThatFit(rows, 200)).toBe(4)
  })

  it('shows at least one row however little room there is', () => {
    expect(rowsThatFit([[0, 80]], 20)).toBe(1)
  })
})

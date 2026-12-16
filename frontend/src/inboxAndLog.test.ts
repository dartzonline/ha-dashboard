import { describe, expect, it } from 'vitest'
import { dayLabel, isoDay, logQueryString, shiftDay } from './houseLog'
import { formatAgo, formatSince, groupBySeverity, sourceLabel } from './inboxApi'
import type { InboxItem } from './inboxApi'

const NOW = Date.UTC(2026, 11, 15, 18, 0, 0)

function item(id: string, severity: InboxItem['severity']): InboxItem {
  const at = new Date(NOW).toISOString()
  return { id, source: 'house watch', title: id, message: '', severity, entityId: null, count: 1, created: at, updated: at, doneAt: null, acknowledged: false }
}

describe('inbox helpers', () => {
  it('groups open items by severity, most urgent first, skipping empty groups', () => {
    const groups = groupBySeverity([item('a', 'info'), item('b', 'critical'), item('c', 'info')])
    expect(groups.map((group) => [group.severity, group.items.map((entry) => entry.id)])).toEqual([['critical', ['b']], ['info', ['a', 'c']]])
  })

  it('says how long in plain words', () => {
    expect(formatSince(new Date(NOW - 20_000).toISOString(), NOW)).toBe('just now')
    expect(formatAgo(new Date(NOW - 12 * 60_000).toISOString(), NOW)).toBe('12 min ago')
    expect(formatSince(new Date(NOW - 185 * 60_000).toISOString(), NOW)).toBe('3 h 5 min')
    expect(formatSince(new Date(NOW - 49 * 3_600_000).toISOString(), NOW)).toBe('2 days')
    expect(sourceLabel('phones')).toBe('Sent to phones')
    expect(sourceLabel('garden')).toBe('Garden')
  })
})

describe('house log helpers', () => {
  it('moves between days across month ends', () => {
    expect(shiftDay('2026-12-01', -1)).toBe('2026-11-30')
    expect(shiftDay('2026-12-31', 1)).toBe('2027-01-01')
    expect(isoDay(new Date(2026, 0, 5))).toBe('2026-01-05')
    expect(dayLabel('2026-12-15', '2026-12-15')).toBe('Today')
    expect(dayLabel('2026-12-14', '2026-12-15')).toBe('Yesterday')
  })

  it('searches every day when an entity or a search is set', () => {
    expect(logQueryString({ day: '2026-12-14', filter: 'doors', search: '', entityId: null })).toBe('day=2026-12-14&filter=doors&limit=300')
    expect(logQueryString({ day: '2026-12-14', filter: 'all', search: ' patio ', entityId: null })).toBe('q=patio&limit=300')
    expect(logQueryString({ day: '2026-12-14', filter: 'all', search: '', entityId: 'lock.front' })).toBe('entity=lock.front&limit=300')
  })
})

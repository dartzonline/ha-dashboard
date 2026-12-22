import { describe, expect, it } from 'vitest'
import { dashboardSections } from './dashboardConfig'
import { groupSections, NAV_GROUPS } from './navGroups'

describe('groupSections', () => {
  it('shows every section exactly once', () => {
    const shown = groupSections(dashboardSections).flatMap((group) => group.sections.map((section) => section.id))
    expect([...shown].sort()).toEqual(dashboardSections.map((section) => section.id).sort())
  })

  it('keeps a section it does not know, and drops an empty column', () => {
    const groups = groupSections([{ id: 'home', label: 'Home', tiles: [] }, { id: 'workshop', label: 'Workshop', tiles: [] }])
    expect(groups.map((group) => group.title)).toEqual([NAV_GROUPS[0].title, NAV_GROUPS[3].title])
    expect(groups[1].sections[0].id).toBe('workshop')
  })
})

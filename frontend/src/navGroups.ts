import type { DashboardSection } from './types'

/** The menu's columns. A section nobody listed (one the household added) joins the last column. */
export const NAV_GROUPS: { title: string; ids: string[] }[] = [
  { title: 'Around the house', ids: ['home', 'lights', 'climate', 'security', 'appliances', 'hatch', 'scenes', 'holiday', 'roborock'] },
  { title: 'How it is doing', ids: ['review', 'insights', 'energy', 'comfort', 'habits', 'health', 'maintenance', 'network', 'adguard'] },
  { title: 'Your day', ids: ['morning', 'weather', 'flights', 'volvo', 'world', 'photos'] },
  { title: 'Behind the scenes', ids: ['rules', 'log', 'system'] },
]

export function groupSections(sections: readonly DashboardSection[]) {
  const listed = new Set(NAV_GROUPS.flatMap((group) => group.ids))
  return NAV_GROUPS.map((group, index) => ({
    title: group.title,
    sections: [
      ...group.ids.flatMap((id) => sections.filter((section) => section.id === id)),
      ...(index === NAV_GROUPS.length - 1 ? sections.filter((section) => !listed.has(section.id)) : []),
    ],
  })).filter((group) => group.sections.length > 0)
}

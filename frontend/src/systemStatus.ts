/** Types and wording for the System page (backend: backend/app/system_status.py). */

export interface VersionRow { installed: string | null; latest: string | null; updateAvailable: boolean }

export interface UpdateRow { entityId: string; name: string; installed: string | null; latest: string | null; kind: 'system' | 'firmware' | 'software' }

export interface OfflineRow { key: string; name: string; entityIds: string[]; reason: 'unavailable' | 'disconnected'; since: number | null; onDashboard: boolean; recent: boolean }

export interface BatteryRow { entityId: string; name: string; level: number | null }

export interface LoopRow { name: string; label: string; lastRun: number | null; everySeconds: number; late: boolean }

export type SystemTab = 'overview' | 'storage' | 'updates' | 'devices'

/** The System screens, in pager order. */
export const SYSTEM_TABS: readonly SystemTab[] = ['overview', 'storage', 'updates', 'devices']

/**
 * The screen a problem is shown on. History, storage and the background jobs have their own
 * screen so the overview fits a wall panel; the add-on still files them under "overview".
 */
export function attentionTab(item: { id: string; tab: SystemTab }): SystemTab {
  return item.id === 'disk' || item.id === 'loops' || item.id === 'recorder' ? 'storage' : item.tab
}

export interface SystemReport {
  headline: string
  attention: { id: string; tab: SystemTab; text: string }[]
  checkedAt: number
  versions: {
    addon: { version?: string; releasedOn?: string | null; title?: string | null } | null
    core: VersionRow | null
    supervisor: VersionRow | null
    os: VersionRow | null
  }
  systemUpdates: string[]
  updates: UpdateRow[]
  connection: { configured: boolean; connected: boolean; authFailed: boolean; statesOk: boolean }
  offline: { recent: OfflineRow[]; longOffline: OfflineRow[] }
  batteries: BatteryRow[]
  recorder: { days: number | null; oldest: number | null; short: boolean; hint: string }
  discovery: { available: boolean; lastError: string | null; pending: number; tiles: number }
  storage: { files: { name: string; bytes: number }[]; ownBytes: number; totalBytes?: number; usedBytes?: number; freeBytes?: number }
  loops: LoopRow[]
}

export function bytesLabel(bytes: number | undefined | null): string {
  if (bytes === undefined || bytes === null || !Number.isFinite(bytes)) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value < 10 && unit > 0 ? value.toFixed(1) : Math.round(value)} ${units[unit]}`
}

/** Seconds-since-epoch as "just now", "4 min ago", "3 h ago", "2 days ago". */
export function agoLabel(epochSeconds: number | null | undefined, nowMs: number = Date.now()): string {
  if (!epochSeconds) return 'Not yet'
  const seconds = Math.max(0, nowMs / 1000 - epochSeconds)
  if (seconds < 90) return 'Just now'
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`
  if (seconds < 172800) return `${Math.round(seconds / 3600)} h ago`
  return `${Math.round(seconds / 86400)} days ago`
}

export function historyLabel(days: number | null): string {
  if (days === null) return 'Unknown'
  if (days < 1) return 'Less than a day'
  return `${Math.floor(days)} day${Math.floor(days) === 1 ? '' : 's'}`
}

export function versionLine(row: VersionRow | null): string {
  if (!row || !row.installed) return 'Not reported'
  return row.updateAvailable && row.latest ? `${row.installed} → ${row.latest} available` : `${row.installed}, up to date`
}

export function tabBadges(report: SystemReport): Record<SystemTab, number> {
  const counts: Record<SystemTab, number> = { overview: 0, storage: 0, updates: 0, devices: 0 }
  for (const item of report.attention) counts[attentionTab(item)] += 1
  return counts
}

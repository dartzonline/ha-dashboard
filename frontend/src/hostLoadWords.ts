export interface Machine {
  id: string
  name: string
  cpu: number | null
  memory: { used: number; total: number; percent: number } | null
  cores: number | null
  load: number[] | null
  uptime: number | null
  disk: { used: number; total: number; percent: number } | null
  temperature?: number | null
  top: { name: string; cpu: number; memory: number }[]
  history: [number, number][]
  error: string | null
}

export type Level = 'calm' | 'busy' | 'full'
export const VERDICT: Record<Level, string> = { calm: 'Calm', busy: 'Busy', full: 'Struggling' }
const RANK: Level[] = ['calm', 'busy', 'full']

export const level = (percent: number | null): Level => percent === null || percent < 75 ? 'calm' : percent < 90 ? 'busy' : 'full'
export const busiest = (machine: Machine): Level => [level(machine.cpu), level(machine.memory?.percent ?? null)].sort((a, b) => RANK.indexOf(b) - RANK.indexOf(a))[0]

export function sizeLabel(bytes: number) {
  const gb = bytes / 1024 ** 3
  return gb >= 1000 ? `${(gb / 1024).toFixed(1)} TB` : `${gb >= 10 ? Math.round(gb) : gb.toFixed(1)} GB`
}

export function upLabel(seconds: number) {
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  if (days) return `${days} day${days === 1 ? '' : 's'} ${hours} h`
  return hours ? `${hours} h ${Math.floor((seconds % 3600) / 60)} min` : `${Math.floor(seconds / 60)} min`
}

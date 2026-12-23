import type { LaundryMachine } from './useHouseChecks'

/** What Home says about a finished load; nothing while no load is waiting. */
export function laundryNotice(machines: LaundryMachine[]): { text: string; late: boolean } | null {
  const waiting = machines.filter((machine) => machine.status === 'waiting')
  if (!waiting.length) return null
  const late = waiting.find((machine) => machine.late)
  if (late) return { text: `Laundry still in the ${late.kind} · ${late.detail.toLowerCase()}`, late: true }
  if (waiting.length > 1) return { text: 'Washer and dryer are done', late: false }
  return { text: `${waiting[0].name} is done · ${waiting[0].detail.toLowerCase()}`, late: false }
}

/** "Dryer · 35 min left", for the Appliances button on Home. */
export function laundryRunning(machines: LaundryMachine[]): string | null {
  const running = machines.filter((machine) => machine.status === 'running')
  if (!running.length) return null
  if (running.length > 1) return 'Washer and dryer on'
  return running[0].minutesLeft ? `${running[0].name} · ${running[0].minutesLeft} min left` : `${running[0].name} running`
}

import { useEffect, useState } from 'react'
import { apiUrl, timeoutSignal } from './api'
import type { Machine } from './hostLoadWords'

/** Processor and memory of the machines behind the panel, asked every `every` milliseconds. */
export function useLoad(every: number) {
  const [machines, setMachines] = useState<Machine[]>([])
  useEffect(() => {
    let alive = true
    async function read() {
      try {
        const response = await fetch(apiUrl('load'), { signal: timeoutSignal(15_000) })
        if (!response.ok) return
        const data = await response.json() as { machines?: Machine[] }
        if (alive) setMachines(data.machines ?? [])
      } catch { /* The next reading tries again. */ }
    }
    void read()
    const timer = window.setInterval(() => void read(), every)
    return () => { alive = false; window.clearInterval(timer) }
  }, [every])
  return machines
}

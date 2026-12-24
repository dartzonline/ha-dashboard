import { useEffect, useState } from 'react'
import { Cpu, X } from 'lucide-react'
import { apiUrl, timeoutSignal } from './api'
import { useDialog } from './ui/useDialog'
import { busiest, level, sizeLabel, upLabel, VERDICT, type Machine } from './hostLoadWords'
import './HostLoad.css'

/** Processor and memory, asked every few seconds; faster while the details are open. */
function useLoad(every: number) {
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

function Ring({ percent, label, big = false }: { percent: number | null; label: string; big?: boolean }) {
  const shown = percent === null ? 0 : Math.max(0, Math.min(100, percent))
  return (
    <span className={`load-ring is-${level(percent)}${big ? ' is-big' : ''}`}>
      <svg viewBox="0 0 36 36" aria-hidden="true">
        <circle className="load-track" cx="18" cy="18" r="14" />
        {shown > 0 && <circle className="load-used" cx="18" cy="18" r="14" pathLength="100" strokeDasharray={`${shown} 100`} />}
      </svg>
      {big && <strong>{percent === null ? '--' : Math.round(percent)}<small>%</small></strong>}
      <small className="load-name">{label}</small>
    </span>
  )
}

function Trend({ values, label }: { values: number[]; label: string }) {
  if (values.length < 3) return null
  const points = values.map((value, index) => `${(index / (values.length - 1)) * 100},${30 - (Math.max(0, Math.min(100, value)) / 100) * 28}`).join(' ')
  return (
    <figure className="load-trend">
      <figcaption>{label}<span>peak {Math.round(Math.max(...values))}%</span></figcaption>
      <svg viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true"><polyline points={points} /></svg>
    </figure>
  )
}

function MachineCard({ machine }: { machine: Machine }) {
  const { memory, disk } = machine
  return (
    <section className="load-machine" aria-label={machine.name}>
      <h3>{machine.name}<span className={`load-verdict is-${busiest(machine)}`}>{machine.error ?? VERDICT[busiest(machine)]}</span></h3>
      {!machine.error && <>
        <div className="load-rings"><Ring big percent={machine.cpu} label="Processor" /><Ring big percent={memory?.percent ?? null} label="Memory" /></div>
        <dl className="load-facts">
          {memory && <div><dt>Memory in use</dt><dd>{sizeLabel(memory.used)} of {sizeLabel(memory.total)}</dd></div>}
          {machine.load && machine.cores && <div><dt>Waiting work</dt><dd>{machine.load[0].toFixed(1)} on {machine.cores} cores</dd></div>}
          {disk && <div><dt>Disk</dt><dd>{sizeLabel(disk.total - disk.used)} free of {sizeLabel(disk.total)}</dd></div>}
          {machine.temperature != null && <div><dt>Processor heat</dt><dd>{Math.round(machine.temperature)} °C</dd></div>}
          {machine.uptime !== null && <div><dt>Running for</dt><dd>{upLabel(machine.uptime)}</dd></div>}
        </dl>
        <Trend values={machine.history.map(([cpu]) => cpu)} label="Processor, last while" />
        <Trend values={machine.history.map(([, used]) => used)} label="Memory, last while" />
        {machine.top.length > 0 && (
          <table className="load-top">
            <thead><tr><th scope="col">Busiest apps</th><th scope="col">CPU</th><th scope="col">Memory</th></tr></thead>
            <tbody>{machine.top.map((app) => <tr key={app.name}><th scope="row">{app.name}</th><td>{Math.round(app.cpu)}%</td><td>{Math.round(app.memory)}%</td></tr>)}</tbody>
          </table>
        )}
      </>}
    </section>
  )
}

function Details({ machines, onClose }: { machines: Machine[]; onClose: () => void }) {
  const ref = useDialog<HTMLElement>({ onClose })
  return (
    <div className="detail-backdrop" role="presentation" onClick={onClose}>
      <section ref={ref} className="detail-sheet glass-strong load-sheet" role="dialog" aria-modal="true" aria-labelledby="load-title" onClick={(event) => event.stopPropagation()}>
        <div className="sheet-handle" aria-hidden="true" />
        <header>
          <span className="detail-icon"><Cpu size={24} aria-hidden="true" /></span>
          <div><p>How busy it is</p><h2 id="load-title">The computer running the house</h2></div>
          <button type="button" className="sheet-close" data-autofocus onClick={onClose} aria-label="Close"><X size={20} aria-hidden="true" /></button>
        </header>
        <div className="load-machines">{machines.map((machine) => <MachineCard key={machine.id} machine={machine} />)}</div>
      </section>
    </div>
  )
}

/** Two small rings in the top bar; a tap opens the details. Nothing is shown until there is a reading. */
export function HostLoad({ onOpen }: { onOpen?: () => void }) {
  const [open, setOpen] = useState(false)
  const machines = useLoad(open ? 5_000 : 15_000)
  // The computer underneath, when it reports, is the one that matters; else Home Assistant's own.
  const shown = machines.find((machine) => !machine.error)
  if (!shown) return null
  const percent = (value: number | null | undefined) => value === null || value === undefined ? 'not read yet' : `${Math.round(value)}%`
  return (
    <>
      <button type="button" className="host-load" onClick={() => { onOpen?.(); setOpen(true) }} aria-label={`${shown.name}: processor ${percent(shown.cpu)}, memory ${percent(shown.memory?.percent)}. Show details`}>
        <Ring percent={shown.cpu} label="CPU" /><Ring percent={shown.memory?.percent ?? null} label="RAM" />
      </button>
      {open && <Details machines={machines} onClose={() => setOpen(false)} />}
    </>
  )
}

import { useCallback, useEffect, useState } from 'react'
import { BatteryLow, CheckCircle2, Refrigerator, Warehouse, WifiOff } from 'lucide-react'
import { readHouse } from './useHouseChecks'
import { PagedList } from './ui/PagedList'
import { EmptyState, InlineError, LoadingState } from './ui/StateMessages'
import './WearPanel.css'

export interface WearItem { id: string; kind: 'battery' | 'network' | 'power' | 'garage'; status: 'act' | 'watch'; name: string; headline: string; advice: string; trend: number[]; entityId: string | null }

const ICON = { battery: BatteryLow, network: WifiOff, power: Refrigerator, garage: Warehouse }

function Trend({ values, label }: { values: number[]; label: string }) {
  if (values.length < 5 || Math.max(...values) - Math.min(...values) < 0.05) return <span aria-hidden="true" />
  const low = Math.min(...values)
  const span = Math.max(...values) - low
  const points = values.map((value, index) => `${(index / (values.length - 1)) * 100},${26 - ((value - low) / span) * 22}`).join(' ')
  return <svg className="wear-trend" viewBox="0 0 100 30" preserveAspectRatio="none" role="img" aria-label={`${label}: from ${values[0]} to ${values[values.length - 1]}`}><polyline points={points} /></svg>
}

/** Things that are slowly failing: batteries, devices that drop off, the fridge and the garage opener. */
export function WearPanel() {
  const [items, setItems] = useState<WearItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(async () => {
    try { setItems((await readHouse<{ items: WearItem[] }>('wear')).items); setError(null) } catch (failure) { setError(failure instanceof Error ? failure.message : 'Could not check for wear') }
  }, [])
  useEffect(() => {
    const first = window.setTimeout(() => void load(), 0)
    return () => window.clearTimeout(first)
  }, [load])
  if (!items) return error ? <InlineError message={error} onRetry={() => void load()} /> : <LoadingState label="Looking for things wearing out" />
  if (!items.length) return <div className="health-clear glass"><EmptyState size="compact" icon={<CheckCircle2 />} title="Nothing is wearing out" hint="Batteries, the network, the fridge and the garage opener all look steady." /></div>
  return (
    <PagedList className="wear-list glass" label="Things wearing out" items={items} render={(item) => {
      const Icon = ICON[item.kind]
      return (
        <li key={item.id} className={`is-${item.status}`}>
          <Icon size={22} aria-hidden="true" />
          <span className="wear-copy"><strong>{item.name}</strong><span>{item.headline}</span><small>{item.advice}</small></span>
          <Trend values={item.trend} label={item.name} />
          <span className="wear-status">{item.status === 'act' ? 'Fix this week' : 'Keep an eye on'}</span>
        </li>
      )
    }} />
  )
}

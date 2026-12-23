import { useCallback, useEffect, useState } from 'react'
import { apiUrl, timeoutSignal } from '../api'
import { HatchArt, HouseArt, LaundryArt, VacuumArt, type HouseArtProps, type MachineState } from '../ui/DeviceArt'

export interface DenCard {
  id: string
  topic: string
  value: string | null
  unit: string
  title: string
  detail: string
  tone: 'plain' | 'warn'
  bars: number[] | null
  usual: number | null
  meter?: { percent: number; target: number | null } | null
  scene?: DenScene | null
}

/** The picture on a card and the light behind it (see backend/app/den_scenes.py). */
export interface DenScene {
  art: string
  light: 'good' | 'warn' | 'danger' | 'heat' | 'cool' | 'off'
  active: boolean
  shown: { washer?: MachineState; dryer?: MachineState; cleaning?: boolean; glow?: string; entity?: string } & HouseArtProps
  picture: { slot: string; version: number; cutout: boolean } | null
}

export interface DenReport {
  timeZone: string
  night: boolean
  den: { temperature: number; unit: string } | null
  outside: { temperature: number | null; sky: string }
  alerts: string[]
  cards: DenCard[]
}

const POLL_MS = 60_000
const CARD_MS = 14_000
/** After this long without an answer the figures are old enough to say so. The clock never stops. */
const STALE_MS = 10 * 60_000
/** A display nobody restarts still has to pick up new versions: it reloads once in the small hours. */
const RELOAD_HOUR = 4
const RELOAD_AFTER_MS = 12 * 3_600_000

function useReport() {
  const [report, setReport] = useState<DenReport | null>(null)
  const [answeredAt, setAnsweredAt] = useState(() => Date.now())
  useEffect(() => {
    let alive = true
    async function load() {
      try {
        const response = await fetch(apiUrl('echo-den'), { signal: timeoutSignal(20_000) })
        if (!response.ok) return
        const next: DenReport = await response.json()
        if (!alive) return
        setReport(next)
        setAnsweredAt(Date.now())
      } catch { /* The last answer stays up; the next minute tries again. */ }
    }
    void load()
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => { alive = false; window.clearInterval(timer) }
  }, [])
  return { report, answeredAt }
}

function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1_000)
    return () => window.clearInterval(timer)
  }, [])
  return now
}

function Bars({ card }: { card: DenCard }) {
  const bars = card.bars ?? []
  if (bars.length < 3) return null
  const top = Math.max(1, card.usual ?? 0, ...bars)
  return (
    <div className="bars" aria-hidden="true">
      {card.usual !== null && <i className="usual" style={{ bottom: `${(card.usual / top) * 100}%` }} />}
      {bars.map((value, index) => <span key={index} className={index === bars.length - 1 ? 'last' : ''} style={{ height: `${Math.max(4, (value / top) * 100)}%` }} />)}
    </div>
  )
}

function Drawing({ scene }: { scene: DenScene }) {
  const { shown } = scene
  if (scene.art === 'house') return <HouseArt garage={shown.garage} door={shown.door} windows={shown.windows} yard={shown.yard} />
  if (scene.art === 'laundry') return <LaundryArt washer={shown.washer ?? 'idle'} dryer={shown.dryer ?? 'idle'} />
  if (scene.art === 'vacuum') return <VacuumArt cleaning={Boolean(shown.cleaning)} docked={false} />
  if (scene.art === 'hatch') return <HatchArt glow={shown.glow ?? null} />
  return null
}

function Scene({ scene, title }: { scene: DenScene; title: string }) {
  const { picture, shown } = scene
  // The title in the address makes a new song a new picture.
  const source = picture ? apiUrl(`pictures/${picture.slot}?v=${picture.version}`) : scene.art === 'cover' ? apiUrl(`entity-picture/${shown.entity}?t=${encodeURIComponent(title)}`) : null
  return (
    <div className={`den-scene light-${scene.light}${scene.active ? ' is-active' : ''}`} aria-hidden="true">
      {shown.glow && !picture ? <span className="den-glow" style={{ background: `radial-gradient(closest-side, ${shown.glow}88, transparent)` }} /> : <span className="den-glow" />}
      {source ? <img className={picture?.cutout ? '' : 'is-photo'} src={source} alt="" /> : <Drawing scene={scene} />}
    </div>
  )
}

/** The den's desk display: the time always, and one thing worth knowing that changes every few seconds. */
export function EchoDen() {
  const now = useNow()
  const { report, answeredAt } = useReport()
  const cards = report?.cards ?? []
  // The card is remembered by id, so a refresh that adds or drops others does not jump.
  const [shownId, setShownId] = useState<string | null>(null)
  const [turn, setTurn] = useState(0)
  const index = Math.max(0, cards.findIndex((card) => card.id === shownId))
  const card = cards[index]
  const nextId = cards.length ? cards[(index + 1) % cards.length].id : null
  const night = Boolean(report?.night)

  const advance = useCallback(() => { setShownId(nextId); setTurn((value) => value + 1) }, [nextId])
  useEffect(() => {
    if (night) return
    const timer = window.setTimeout(advance, CARD_MS)
    return () => window.clearTimeout(timer)
  }, [advance, night, turn])

  const [openedAt] = useState(() => Date.now())
  const zone = report?.timeZone
  const date = new Date(now)
  const hour = date.getHours()
  useEffect(() => {
    if (hour === RELOAD_HOUR && Date.now() - openedAt > RELOAD_AFTER_MS && navigator.onLine) window.location.reload()
  }, [hour, openedAt])

  const time = date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', timeZone: zone })
  const [clock, meridiem] = time.split(/\s(?=[AP]M$)/i)
  const stale = now - answeredAt > STALE_MS
  const outside = report?.outside.temperature

  const alerts = report && report.alerts.length > 0 && <div className="den-alerts" role="alert">{report.alerts.slice(0, 2).map((text) => <p key={text}>{text}</p>)}</div>

  return (
    <main className={`den${night ? ' is-night' : ''}`} onClick={advance}>
      <section className="den-clock" aria-label="Clock">
        <p className="den-date">{date.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric', timeZone: zone })}</p>
        {alerts}
        <p className="den-time">{clock}{meridiem && <small>{meridiem}</small>}</p>
        <dl className="den-air">
          {report?.den && <div><dt>Den</dt><dd>{Math.round(report.den.temperature)}°</dd></div>}
          {outside != null && <div><dt>Outside</dt><dd>{Math.round(outside)}°{report?.outside.sky && <small>{report.outside.sky}</small>}</dd></div>}
        </dl>
      </section>

      <section className="den-card" aria-label="Around the house">
        {card && !night && (
          <article key={`${card.id}-${turn}`} className={`${card.tone === 'warn' ? 'is-warn' : ''} ${(card.bars?.length ?? 0) < 3 ? 'is-plain' : ''} ${card.detail.length > 90 ? 'is-long' : ''} ${card.scene ? 'has-scene' : ''}`.trim()}>
            <h2>{card.topic}</h2>
            {card.scene && <Scene scene={card.scene} title={card.title} />}
            <div className="den-words">
              {card.value !== null && <p className={`den-value${card.value.length > 6 ? ' is-wide' : ''}`}>{card.value}{card.unit && <small>{card.unit}</small>}</p>}
              <div><p className="den-title">{card.title}</p>
              {card.detail && <p className="den-detail">{card.detail}</p>}</div>
            </div>
            {card.meter && <div className="den-meter" aria-hidden="true"><i style={{ width: `${card.meter.percent}%` }} className={card.scene?.active ? 'is-charging' : ''} />{card.meter.target && card.meter.target < 100 ? <b style={{ left: `${card.meter.target}%` }} /> : null}</div>}
            <Bars card={card} />
          </article>
        )}
        {stale && <p className="den-stale">Not updated for {Math.round((now - answeredAt) / 60_000)} min</p>}
        {!night && cards.length > 1 && <div className="den-dots" aria-hidden="true">{cards.map((item, position) => <i key={item.id} className={position === index ? 'on' : ''} />)}</div>}
      </section>
    </main>
  )
}

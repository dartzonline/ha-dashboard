import { createElement, useState } from 'react'
import { Activity, ArrowDown, ArrowUp, Car, CircleCheck, DoorOpen, Droplets, KeyRound, Lightbulb, LoaderCircle, Refrigerator, RotateCw, ShieldCheck, Sparkles, Thermometer, TriangleAlert, Wifi, Zap, type LucideIcon } from 'lucide-react'
import { PageFrame } from './ui/PageFrame'
import { EmptyState, LoadingState } from './ui/StateMessages'
import { TabPager } from './ui/TabPager'
import { changeText, factNumber, type Review, type ReviewFact, type ReviewKind, type ReviewObservation, type ReviewReport } from './useReview'
import './ReviewView.css'

const TABS: { id: ReviewKind; label: string }[] = [
  { id: 'week', label: 'This week' },
  { id: 'month', label: 'This month' },
  { id: 'now', label: 'Right now' },
]

const COPY: Record<ReviewKind, { action: string; empty: string; compared: string }> = {
  week: { action: 'Review the week', empty: 'No weekly review yet', compared: 'against the week before' },
  month: { action: 'Review the month', empty: 'No monthly review yet', compared: 'against the month before' },
  now: { action: 'Look at everything now', empty: 'Ask for a look at the whole house', compared: 'with every device as it is now' },
}

const TONE_WORD: Record<ReviewObservation['tone'], string> = {
  change: 'Changed', pattern: 'Pattern', problem: 'Needs a look', saving: 'Could save', good: 'Going well',
}

const day = (value: string) => new Date(`${value}T12:00:00`).toLocaleDateString([], { month: 'short', day: 'numeric' })
const moment = (value: string) => new Date(value).toLocaleString([], { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

/** A picture for the finding, so a card is recognised before it is read. */
function iconFor(fact: ReviewFact | undefined): LucideIcon {
  if (!fact) return Sparkles
  if (fact.unit === 'kWh' || fact.unit === 'W') return Zap
  if (/^°/.test(fact.unit)) return Thermometer
  if (/%/.test(fact.unit)) return Droplets
  if (/\/s$|bps$/.test(fact.unit)) return Wifi
  if (/quer|adguard/i.test(fact.name)) return ShieldCheck
  if (/fridge|refrigerator/i.test(fact.name)) return Refrigerator
  if (/door|gate|window/i.test(fact.name)) return DoorOpen
  if (/light|lamp|plug|tree|lawn/i.test(fact.name)) return Lightbulb
  if (/\bmi\b|\bkm\b/.test(fact.unit)) return Car
  return Activity
}

const factOf = (item: ReviewObservation, report: ReviewReport) => item.facts.map((id) => report.facts[id]).find(Boolean)

/** The date of each daily value; the last one is the last day of the period. */
function dayAt(report: ReviewReport, index: number, length: number) {
  const date = new Date(`${report.to}T12:00:00`)
  date.setDate(date.getDate() - (length - 1 - index))
  return date
}

function Change({ fact }: { fact: ReviewFact }) {
  const text = changeText(fact)
  if (!text) return null
  const Arrow = fact.changePct! > 0 ? ArrowUp : fact.changePct! < 0 ? ArrowDown : null
  return <span className="review-change">{Arrow && <Arrow size={14} aria-hidden="true" />}{text}</span>
}

/** Daily bars with last period's average as a dashed line. `large` adds days, the peak and a tap for each day. */
function DailyBars({ fact, report, large = false }: { fact: ReviewFact; report: ReviewReport; large?: boolean }) {
  const [picked, setPicked] = useState<number | null>(null)
  const values = fact.daily.filter((value): value is number => value !== null)
  if (values.length < 3) return null
  const top = Math.max(...values, fact.previous ?? 0)
  // A temperature's story is in its last few degrees, so readings start a little under their lowest day.
  const low = Math.min(...values, fact.previous ?? Infinity)
  const floor = /^°/.test(fact.unit) ? low - (top - low) * 0.35 : 0
  const share = (value: number) => `${Math.max(3, ((value - floor) / (top - floor || 1)) * 100)}%`
  const peak = fact.daily.indexOf(Math.max(...values))
  const count = fact.daily.length
  const labelled = (index: number) => (picked === null ? index === peak : index === picked)
  return (
    <div className={`review-bars${large ? ' is-large' : ''}`} role={large ? 'group' : 'img'} aria-label={`${fact.name} by day${large ? '' : `: ${values.map(factNumber).join(', ')}`}`}>
      <div className="review-plot">
        {fact.previous !== null && <span className="review-before" style={{ bottom: share(fact.previous) }}>{large && <small>{report.kind === 'month' ? 'Last month' : 'Last week'} {factNumber(fact.previous)}</small>}</span>}
        {fact.daily.map((value, index) => {
          const style = { height: value === null ? 0 : share(value) }
          if (!large) return <span key={index} className="review-bar"><i style={style} /></span>
          const name = dayAt(report, index, count).toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' })
          return (
            <button type="button" key={index} className={`review-bar${labelled(index) ? ' is-picked' : ''}`} disabled={value === null} onClick={() => setPicked(picked === index ? null : index)} aria-label={`${name}: ${value === null ? 'no data' : `${factNumber(value)} ${fact.unit}`}`}>
              <i style={style}>{value !== null && labelled(index) && <b>{factNumber(value)}</b>}</i>
            </button>
          )
        })}
      </div>
      {large && (
        <div className="review-days" aria-hidden="true">
          {fact.daily.map((_, index) => {
            const date = dayAt(report, index, count)
            return <span key={index}>{count <= 7 ? date.toLocaleDateString([], { weekday: 'short' }) : (count - 1 - index) % 7 === 0 ? date.toLocaleDateString([], { month: 'short', day: 'numeric' }) : ''}</span>
          })}
        </div>
      )}
    </div>
  )
}

/** Hours a day, as the part of a clock's ring they fill. */
function DayRing({ hours }: { hours: number }) {
  return (
    <svg className="review-ring" viewBox="0 0 40 40" role="img" aria-label={`${factNumber(hours)} of 24 hours`}>
      <circle cx="20" cy="20" r="16" />
      <circle cx="20" cy="20" r="16" pathLength="24" strokeDasharray={`${Math.min(24, hours)} 24`} transform="rotate(-90 20 20)" />
    </svg>
  )
}

function Figure({ fact }: { fact: ReviewFact }) {
  return <strong className="review-figure reading">{factNumber(fact.current)}<small>{fact.unit.replace('/day', ' a day')}</small></strong>
}

function Topic({ item, fact }: { item: ReviewObservation; fact?: ReviewFact }) {
  return <header><span className="review-icon" aria-hidden="true">{createElement(iconFor(fact), { size: 18 })}</span><h3>{item.title}</h3>{item.tone !== 'change' && <span className="review-tone">{TONE_WORD[item.tone]}</span>}</header>
}

/** The main finding, with its chart drawn large. */
function MainFinding({ item, report }: { item: ReviewObservation; report: ReviewReport }) {
  const fact = factOf(item, report)
  return (
    <article className={`review-main glass is-${item.tone}`}>
      <Topic item={item} fact={fact} />
      <div className="review-main-body">
        <div>
          {fact && <small className="review-name">{fact.name}</small>}
          {fact && <Figure fact={fact} />}
          {fact && <Change fact={fact} />}
          <p>{item.detail}</p>
        </div>
        {fact && <DailyBars key={report.id} fact={fact} report={report} large />}
      </div>
    </article>
  )
}

function Finding({ item, report }: { item: ReviewObservation; report: ReviewReport }) {
  const fact = factOf(item, report)
  const ring = fact?.unit === 'h/day'
  return (
    <article className={`review-item glass is-${item.tone}`}>
      <Topic item={item} fact={fact} />
      <p>{item.detail}</p>
      {fact && (
        <footer>
          <div><small className="review-name">{fact.name}</small><Figure fact={fact} /><Change fact={fact} /></div>
          {ring ? <DayRing hours={fact.current} /> : <DailyBars fact={fact} report={report} />}
        </footer>
      )}
    </article>
  )
}

/** `gemini-3.8-flash` as Google writes it: "Gemini 3.8 Flash". */
const modelName = (id: string) => id.split('-').map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(' ')

/** What to do when the add-on has no key: where it goes, and what Google will and will not see. */
function KeyHelp() {
  return (
    <div className="review-setup glass">
      <KeyRound size={26} aria-hidden="true" />
      <h3>Add a Gemini API key to start</h3>
      <ol>
        <li>Create a key in Google AI Studio.</li>
        <li>In Home Assistant, open this add-on&apos;s Configuration tab and paste it into <b>gemini_api_key</b>.</li>
        <li>Save, then restart the add-on. The first review is written on the next review day, or when you ask.</li>
      </ol>
      <p><b>Sent to Google:</b> device names, daily totals and averages, and current states. <b>Never sent:</b> names of people, phones, locations, cameras or addresses.</p>
      <p>On Google&apos;s free tier, what you send may be used to improve its products. On a paid key it is not.</p>
    </div>
  )
}

/** The AI's read of the house: one report at a time, each observation beside the figures it rests on. */
export function ReviewView({ review, slide, onSelectSlide }: { review: Review; slide: number; onSelectSlide: (index: number) => void }) {
  const tab = TABS[Math.max(0, Math.min(slide, TABS.length - 1))]
  const { status, failed, refused, run } = review
  const report = status?.latest[tab.id] ?? null
  const running = status?.running ?? null
  const error = refused ?? (status?.error?.kind === tab.id && !running ? status.error.message : null)
  const next = tab.id === 'now' ? null : status?.next?.[tab.id]
  const copy = COPY[tab.id]
  const button = status?.configured && (
    <button type="button" className="review-run" disabled={running !== null} onClick={() => void run(tab.id)}>
      {running ? <LoaderCircle size={18} className="spin" aria-hidden="true" /> : <RotateCw size={18} aria-hidden="true" />}
      {running === tab.id ? 'Reading the house…' : running ? 'Another review is running' : copy.action}
    </button>
  )
  const quota = status?.configured ? status.quota : null
  const allowance = quota && (
    <span className="review-quota" title={quota.models.map((item) => `${modelName(item.model)}: ${item.used} of ${item.limit} used`).join('\n')}>
      <span aria-hidden="true">{quota.models.map((item) => <i key={item.model}><b style={{ width: `${(item.left / item.limit) * 100}%` }} /></i>)}</span>
      {quota.left} requests left today
    </span>
  )
  const problem = error ? <p className="review-error" role="alert"><TriangleAlert size={18} aria-hidden="true" />{error}</p> : undefined

  return (
    <PageFrame
      title="House review"
      className="review-view"
      meta={report ? `${day(report.from)} to ${day(report.to)}, ${copy.compared} · ${modelName(report.model)}, ${moment(report.createdAt)}` : undefined}
      actions={report ? <>{problem ?? allowance}{button}</> : undefined}
    >
      {!status ? (failed ? <EmptyState title="The review is not available" hint="The panel could not reach the add-on. It will try again shortly." /> : <LoadingState label="Opening the house review" />)
        : !report ? (status.configured
          ? <EmptyState title={copy.empty} hint={problem || (next ? `The next one is due ${moment(next)}.` : 'Every device, plus the past week, in one read.')} action={button} />
          : <KeyHelp />)
          : (
            <div className="review-page">
              <section className="review-lead" aria-label="Summary">
                <h3>{report.headline}</h3>
                <p>{report.summary}</p>
              </section>
              {report.observations[0] && <MainFinding item={report.observations[0]} report={report} />}
              {report.observations.length > 1 && (
                <section className="review-items" aria-label="Other findings">
                  {report.observations.slice(1).map((item) => <Finding key={item.title} item={item} report={report} />)}
                </section>
              )}
              {report.suggestions.length > 0 && (
                <section className="review-try" aria-label="Worth trying">
                  <h4>Worth trying</h4>
                  <ul>{report.suggestions.map((item) => <li key={item.title}><CircleCheck size={17} aria-hidden="true" />{item.title}</li>)}</ul>
                </section>
              )}
            </div>
          )}
      <TabPager label="Review screens" idPrefix="review" tabs={TABS} active={tab.id} onChange={(id) => onSelectSlide(TABS.findIndex((item) => item.id === id))} />
    </PageFrame>
  )
}

import { useEffect, useState } from 'react'
import { AlertTriangle, Check, Clock, Plus, Workflow, X } from 'lucide-react'
import type { HAEntity } from './types'
import { EntityList, RuleEditor } from './RuleEditor'
import { emptyDraft, ranWords, ruleSentence, type Rule, type RuleDraft } from './ruleSentence'
import { useRules, type RuleTemplate } from './useRules'
import { RuleSuggestions } from './RuleSuggestions'
import { EmptyState, InlineError, LoadingState } from './ui/StateMessages'
import { PageFrame } from './ui/PageFrame'
import './RulesView.css'

interface RulesViewProps {
  entities: Map<string, HAEntity>
  /** Accepted so the page matches its siblings; rules run in the add-on, not through the browser. */
  onService?: (domain: string, service: string, data: Record<string, unknown>) => Promise<unknown>
}

function useNow(everyMs = 30_000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), everyMs)
    return () => window.clearInterval(timer)
  }, [everyMs])
  return now
}

function draftOf(rule: Rule): RuleDraft {
  return { name: rule.name, enabled: rule.enabled, trigger: rule.trigger, conditions: rule.conditions, actions: rule.actions, ...(rule.template ? { template: rule.template } : {}) }
}

function brokenWords(reason: string, entities: Map<string, HAEntity>) {
  return reason.startsWith("Can't find") ? `A device in this rule is missing from Home Assistant. ${reason}` : reason
    .replace(/\b([a-z_]+\.[a-z0-9_]+)\b/g, (id) => String(entities.get(id)?.attributes.friendly_name ?? id))
}

function TemplateCard({ template, entities, onAdd }: { template: RuleTemplate; entities: Map<string, HAEntity>; onAdd: (entityIds?: string[]) => Promise<unknown> }) {
  const [picking, setPicking] = useState(false)
  const [lights, setLights] = useState<string[]>([])
  const [state, setState] = useState<'idle' | 'busy' | 'added' | string>('idle')

  async function add(entityIds?: string[]) {
    setState('busy')
    try {
      await onAdd(entityIds)
      setState('added')
      setPicking(false)
    } catch (failure) {
      setState(failure instanceof Error ? failure.message : 'Could not add it')
    }
  }

  return (
    <li className="rules-template">
      <div className="rules-template-row">
        <div>
          <strong>{template.title}</strong>
          <p>{template.description}</p>
        </div>
        <button type="button" className="rule-button" disabled={state === 'busy'} onClick={() => template.needsLights ? setPicking(!picking) : void add()}>
          {state === 'added' ? <><Check aria-hidden="true" /> Added</> : <><Plus aria-hidden="true" /> Add</>}
        </button>
      </div>
      {picking && (
        <div className="rules-template-pick">
          <EntityList label="Lights to turn on" entities={entities} domains={['light', 'switch']} selected={lights}
            onPick={(id) => setLights(lights.includes(id) ? lights.filter((item) => item !== id) : [...lights, id])} />
          <button type="button" className="rule-button is-primary" disabled={!lights.length || state === 'busy'} onClick={() => void add(lights)}>
            Add with {lights.length || 'no'} {lights.length === 1 ? 'light' : 'lights'}
          </button>
        </div>
      )}
      {state !== 'idle' && state !== 'busy' && state !== 'added' && <p className="rule-error">{state}</p>}
    </li>
  )
}

export function RulesView({ entities }: RulesViewProps) {
  const rules = useRules()
  const now = useNow()
  const [editing, setEditing] = useState<{ rule: Rule | null } | null>(null)
  const [tab, setTab] = useState<'suggested' | 'activity' | 'presence' | 'templates'>('suggested')
  const [failure, setFailure] = useState<string | null>(null)
  const active = rules.rules.filter((rule) => rule.enabled).length
  const broken = rules.rules.filter((rule) => rule.broken).length

  function toggle(rule: Rule) {
    setFailure(null)
    rules.setEnabled(rule.id, !rule.enabled).catch((error: Error) => setFailure(error.message))
  }

  return (
    <PageFrame
      className="rules-view"
      title="Rules"
      icon={<Workflow />}
      tone={broken ? 'warn' : 'neutral'}
      meta={rules.loaded ? `${active} on · ${rules.rules.length} in all${broken ? ` · ${broken} need fixing` : ''}` : undefined}
      actions={(
        <button type="button" className="rule-button is-primary" disabled={rules.rules.length >= rules.maxRules} onClick={() => setEditing({ rule: null })}>
          <Plus aria-hidden="true" /> New rule
        </button>
      )}
    >
      {failure && <InlineError message={failure} />}
      {rules.messages.length > 0 && (
        <ul className="rules-messages" aria-label="Messages from rules">
          {rules.messages.slice(0, 2).map((message) => (
            <li key={message.id} className="glass">
              <span><strong>{message.message}</strong><small>{message.ruleName} · {ranWords(message.at, now)}</small></span>
              <button type="button" className="rule-icon-button" aria-label="Dismiss message" onClick={() => void rules.dismissMessage(message.id)}><X aria-hidden="true" /></button>
            </li>
          ))}
        </ul>
      )}
      <div className="rules-layout" data-swipe-ignore>
        <section className="rules-list glass" aria-label="Rules">
          {!rules.loaded && !rules.failed && <LoadingState label="Loading rules" size="compact" />}
          {rules.failed && !rules.loaded && <InlineError message="Couldn't reach the add-on for the rules." onRetry={() => void rules.reload()} />}
          {rules.loaded && rules.rules.length === 0 && (
            <EmptyState size="compact" icon={<Workflow />} title="No rules yet" hint="Start from a ready-made rule on the right, or make your own." />
          )}
          <ul>
            {rules.rules.map((rule) => (
              <li key={rule.id} className={`rules-row${rule.broken ? ' is-broken' : ''}${rule.enabled ? '' : ' is-off'}`}>
                <button type="button" className="rules-row-main" onClick={() => setEditing({ rule })} aria-label={`Edit ${rule.name}`}>
                  <span className="rules-row-name">{rule.name}</span>
                  <span className="rules-row-sentence">{ruleSentence(rule, entities)}</span>
                  <span className="rules-row-meta">
                    {rule.broken
                      ? <span className="rules-broken"><AlertTriangle aria-hidden="true" /> {brokenWords(rule.broken, entities)}</span>
                      : <><Clock aria-hidden="true" /> {ranWords(rule.lastRun?.at, now)}{rule.lastRun && !rule.lastRun.ok ? ' · had a problem' : ''}{rule.waitingUntil ? ' · waiting' : ''}</>}
                  </span>
                </button>
                <button type="button" role="switch" aria-checked={rule.enabled} aria-label={`${rule.name} ${rule.enabled ? 'on' : 'off'}`} className="rules-switch" onClick={() => toggle(rule)}>
                  <span aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </section>
        <section className="rules-side glass" aria-label="Activity and templates">
          <div className="rule-choice rules-tabs" role="tablist" aria-label="Show">
            <button type="button" role="tab" aria-selected={tab === 'suggested'} aria-pressed={tab === 'suggested'} onClick={() => setTab('suggested')}>Suggested</button>
            <button type="button" role="tab" aria-selected={tab === 'activity'} aria-pressed={tab === 'activity'} onClick={() => setTab('activity')}>Recent</button>
            <button type="button" role="tab" aria-selected={tab === 'presence'} aria-pressed={tab === 'presence'} onClick={() => setTab('presence')}>People</button>
            <button type="button" role="tab" aria-selected={tab === 'templates'} aria-pressed={tab === 'templates'} onClick={() => setTab('templates')}>Ready-made</button>
          </div>
          <div className="rules-side-body" role="tabpanel">
            {tab === 'suggested' && <RuleSuggestions onAdded={() => void rules.reload()} />}
            {tab === 'activity' && (
              rules.activity.length === 0
                ? <EmptyState size="compact" title="No rule has run yet" />
                : (
                  <ul className="rules-feed">
                    {rules.activity.map((item, index) => (
                      <li key={`${item.at}-${index}`}>
                        <strong>{item.ruleName}</strong>
                        <span>{item.text}</span>
                        <small className={item.ok ? undefined : 'rule-error'}>{ranWords(item.at, now)}{item.ok ? '' : ' · had a problem'}</small>
                      </li>
                    ))}
                  </ul>
                )
            )}
            {tab === 'presence' && (
              <>
                <div className="rules-people">
                  {(rules.presence?.people ?? []).map((person) => (
                    <span key={person.phone} className={`rules-person${person.home ? ' is-home' : ''}`}>{person.name} · {person.home ? 'home' : 'away'}</span>
                  ))}
                  {rules.presence && rules.presence.people.length === 0 && <p className="rule-hint">Pick the household phones in the home mode settings.</p>}
                </div>
                <label className="rule-check rules-departure">
                  <input type="checkbox" checked={rules.settings.departureCheck} onChange={(event) => { setFailure(null); rules.saveSettings(event.target.checked).catch((error: Error) => setFailure(error.message)) }} />
                  When everyone leaves, send one alert listing anything unlocked, open or on
                </label>
                {(rules.presence?.events.length ?? 0) === 0
                  ? <EmptyState size="compact" title="No comings or goings yet" />
                  : (
                    <ul className="rules-feed">
                      {rules.presence?.events.map((event, index) => (
                        <li key={`${event.at}-${index}`}>
                          <strong>{event.text}</strong>
                          {event.leftBehind && event.leftBehind.length > 0 && <span>Left: {event.leftBehind.join(', ')}</span>}
                          <small>{ranWords(event.at, now)}</small>
                        </li>
                      ))}
                    </ul>
                  )}
              </>
            )}
            {tab === 'templates' && (
              <>
                <p className="rule-hint">Added rules start switched off. Turn them on when ready.</p>
                <ul className="rules-templates">
                  {rules.templates.map((template) => (
                    <TemplateCard key={template.id} template={template} entities={entities} onAdd={(entityIds) => rules.addTemplate(template.id, entityIds)} />
                  ))}
                </ul>
              </>
            )}
          </div>
        </section>
      </div>
      {editing && (
        <RuleEditor
          key={editing.rule?.id ?? 'new'}
          initial={editing.rule ? draftOf(editing.rule) : emptyDraft()}
          isNew={!editing.rule}
          entities={entities}
          onClose={() => setEditing(null)}
          onSave={(draft) => editing.rule ? rules.update(editing.rule.id, draft) : rules.create(draft)}
          onDelete={editing.rule ? () => rules.remove(editing.rule!.id) : undefined}
          onRunNow={editing.rule ? () => rules.runNow(editing.rule!.id) : undefined}
        />
      )}
    </PageFrame>
  )
}

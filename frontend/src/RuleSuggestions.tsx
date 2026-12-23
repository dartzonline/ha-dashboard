import { useCallback, useEffect, useState } from 'react'
import { Lightbulb } from 'lucide-react'
import { readHouse, sendHouse } from './useHouseChecks'
import { EmptyState, InlineError, LoadingState } from './ui/StateMessages'

export interface Suggestion { id: string; title: string; because: string }

/** Rules the panel worked out from the week's habits; each takes one yes or no. */
export function RuleSuggestions({ onAdded }: { onAdded: () => void }) {
  const [items, setItems] = useState<Suggestion[] | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(async () => {
    try { setItems((await readHouse<{ suggestions: Suggestion[] }>('rule-suggestions')).suggestions); setError(null) } catch (failure) { setError(failure instanceof Error ? failure.message : 'Could not look for patterns') }
  }, [])
  useEffect(() => {
    const first = window.setTimeout(() => void load(), 0)
    return () => window.clearTimeout(first)
  }, [load])

  async function answer(item: Suggestion, yes: boolean) {
    setBusy(item.id)
    try {
      setItems((await sendHouse<{ suggestions: Suggestion[] }>(`rule-suggestions/${encodeURIComponent(item.id)}/${yes ? 'accept' : 'dismiss'}`, 'POST')).suggestions)
      setError(null)
      if (yes) onAdded()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not save')
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      {error && <InlineError message={error} onRetry={items ? undefined : () => void load()} />}
      {!items ? !error && <LoadingState size="compact" label="Looking for patterns" /> : !items.length ? <EmptyState size="compact" icon={<Lightbulb />} title="No suggestions right now" hint="When something keeps happening, a rule for it shows up here." /> : (
        <ul className="rules-suggestions">
          {items.map((item) => (
            <li key={item.id}>
              <strong>{item.title}</strong>
              <p>{item.because}</p>
              <div>
                <button type="button" className="rule-button is-primary" disabled={busy !== null} onClick={() => void answer(item, true)}>Yes, do it</button>
                <button type="button" className="rule-button" disabled={busy !== null} onClick={() => void answer(item, false)}>No thanks</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

import { useEffect, useState } from 'react'
import { ArrowDownToLine, CheckCircle2, X } from 'lucide-react'
import { apiUrl, responseError, timeoutSignal } from './api'
import './StableImport.css'

interface ImportResult {
  source: string
  imported: string[]
  skipped: { setting: string; reason: string }[]
}

const DISMISS_KEY = 'home-panel-stable-import-dismissed'

/**
 * On a preview build, offers to copy the household's settings from the stable Home Panel (guest
 * Wi-Fi, quick links, lights auto-off leaves alone, bin night, phone alerts...). The preview has its
 * own data folder, so without this it starts from the defaults. Read-only on the stable side.
 */
export function StableImport({ onImported }: { onImported?: () => void }) {
  const [preview, setPreview] = useState(false)
  const [dismissed, setDismissed] = useState(() => window.localStorage.getItem(DISMISS_KEY) === '1')
  const [source, setSource] = useState(() => `http://${window.location.hostname || 'homeassistant.local'}:8000`)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)

  useEffect(() => {
    const abort = new AbortController()
    fetch(apiUrl('about'), { signal: abort.signal, cache: 'no-store' })
      .then((response) => (response.ok ? response.json() : null))
      .then((about: { version?: string } | null) => setPreview(Boolean(about?.version?.includes('-'))))
      .catch(() => undefined)
    return () => abort.abort()
  }, [])

  if (!preview || (dismissed && !result)) return null

  async function copy() {
    setBusy(true)
    setError(null)
    try {
      const response = await fetch(apiUrl('import/stable'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source: source.trim() }),
        signal: timeoutSignal(30_000),
      })
      if (!response.ok) throw await responseError(response, 'Could not copy the settings')
      setResult(await response.json())
      onImported?.()
    } catch (copyError) {
      setError(copyError instanceof Error ? copyError.message : 'Could not copy the settings')
    } finally {
      setBusy(false)
    }
  }

  function dismiss() {
    window.localStorage.setItem(DISMISS_KEY, '1')
    setDismissed(true)
    setResult(null)
  }

  return (
    <section className="stable-import glass-inset" aria-label="Copy settings from the stable panel">
      <header>
        <ArrowDownToLine size={18} aria-hidden="true" />
        <strong>Bring over your settings</strong>
        <button type="button" className="stable-import-close" aria-label="Hide this" onClick={dismiss}><X size={16} aria-hidden="true" /></button>
      </header>
      {result ? (
        <>
          <p className="stable-import-done"><CheckCircle2 size={16} aria-hidden="true" />
            {result.imported.length ? `Copied ${result.imported.length} from ${result.source}: ${result.imported.join(', ')}.` : 'Nothing to copy: the stable panel uses the defaults.'}
          </p>
          {result.skipped.length > 0 && (
            <p className="stable-import-note">Skipped: {result.skipped.map((item) => `${item.setting} (${item.reason})`).join('; ')}.</p>
          )}
          <div className="stable-import-actions">
            <button type="button" className="is-primary" onClick={() => window.location.reload()}>Reload to apply</button>
            <button type="button" onClick={dismiss}>Done</button>
          </div>
        </>
      ) : (
        <>
          <p className="stable-import-note">This preview keeps its own settings. Copy guest Wi-Fi, quick links, Night Mode and auto-off lights, bin night, phone alerts and the rest from the stable Home Panel. Nothing changes there.</p>
          <label className="stable-import-field">Stable panel address
            <input value={source} onChange={(event) => setSource(event.target.value)} inputMode="url" autoComplete="off" spellCheck={false} />
          </label>
          {error && <p className="detail-error" role="alert">{error}</p>}
          <div className="stable-import-actions">
            <button type="button" className="is-primary" disabled={busy || !source.trim()} onClick={() => void copy()}>{busy ? 'Copying…' : 'Copy settings'}</button>
          </div>
        </>
      )}
    </section>
  )
}

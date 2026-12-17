import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, BatteryLow, CheckCircle2, Cpu, Download, HardDrive, History, Plug, RotateCw, Server, Timer, WifiOff } from 'lucide-react'
import { apiUrl, responseError, timeoutSignal } from './api'
import { tidyName } from './entityNames'
import { agoLabel, attentionTab, bytesLabel, historyLabel, SYSTEM_TABS, tabBadges, versionLine, type SystemReport, type SystemTab } from './systemStatus'
import { EmptyState, InlineError, LoadingState } from './ui/StateMessages'
import { GlassCard, PageFrame, type Tone } from './ui/PageFrame'
import { PagedList } from './ui/PagedList'
import { TabPager } from './ui/TabPager'
import './SystemView.css'

const REFRESH_MS = 60_000

function useSystemReport() {
  const [report, setReport] = useState<SystemReport | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (fresh = false) => {
    try {
      const response = await fetch(apiUrl(`system${fresh ? '?fresh=true' : ''}`), { signal: timeoutSignal(30_000) })
      if (!response.ok) throw await responseError(response, 'Could not check the system')
      setReport(await response.json() as SystemReport)
      setError(null)
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Could not check the system')
    }
  }, [])

  useEffect(() => {
    const first = window.setTimeout(() => void load(), 0)
    const timer = window.setInterval(() => void load(), REFRESH_MS)
    return () => { window.clearTimeout(first); window.clearInterval(timer) }
  }, [load])

  return { report, error, load }
}

function Row({ label, value, warn = false }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className={`system-row ${warn ? 'is-warn' : ''}`.trim()}>
      <dt>{label}</dt>
      <dd>{warn && <AlertTriangle aria-hidden="true" />}{value}</dd>
    </div>
  )
}

function Overview({ report }: { report: SystemReport }) {
  const { versions, connection, discovery } = report
  const addon = versions.addon
  const connectionText = connection.authFailed ? 'Token refused' : connection.connected ? 'Connected, live updates on' : 'Disconnected'
  return (
    <div className="system-grid">
      <GlassCard className="system-card">
        <h3><Server aria-hidden="true" /> Versions</h3>
        <dl>
          <Row label="Home Panel" value={addon?.version ? `${addon.version}${addon.releasedOn ? `, released ${addon.releasedOn}` : ''}` : 'Not reported'} />
          <Row label="Home Assistant" value={versionLine(versions.core)} warn={Boolean(versions.core?.updateAvailable)} />
          {versions.supervisor && <Row label="Supervisor" value={versionLine(versions.supervisor)} warn={versions.supervisor.updateAvailable} />}
          {versions.os && <Row label="Operating system" value={versionLine(versions.os)} warn={versions.os.updateAvailable} />}
        </dl>
      </GlassCard>
      <GlassCard className="system-card">
        <h3><Plug aria-hidden="true" /> Home Assistant link</h3>
        <dl>
          <Row label="Connection" value={connectionText} warn={!connection.connected || connection.authFailed} />
          <Row label="Reading devices" value={connection.statesOk ? 'Working' : 'Failing'} warn={!connection.statesOk} />
          <Row label="New-device check" value={!discovery.available ? 'Not running' : discovery.lastError ? `Failing: ${discovery.lastError}` : 'Working'} warn={Boolean(discovery.lastError)} />
          <Row label="Devices waiting" value={`${discovery.pending} to approve · ${discovery.tiles} added`} />
        </dl>
      </GlassCard>
    </div>
  )
}

/** History, disk and the add-on's own jobs: the housekeeping, on a screen of its own. */
function Storage({ report }: { report: SystemReport }) {
  const { recorder, storage, loops } = report
  const freeShare = storage.totalBytes ? (storage.freeBytes ?? 0) / storage.totalBytes : null
  return (
    <div className="system-grid">
      <GlassCard className="system-card">
        <h3><History aria-hidden="true" /> History kept</h3>
        <dl>
          <Row label="Oldest history" value={historyLabel(recorder.days)} warn={recorder.short} />
        </dl>
        {recorder.short && <p className="system-hint">{recorder.hint}</p>}
      </GlassCard>
      <GlassCard className="system-card">
        <h3><HardDrive aria-hidden="true" /> Storage</h3>
        <dl>
          <Row label="Disk free" value={storage.totalBytes ? `${bytesLabel(storage.freeBytes)} of ${bytesLabel(storage.totalBytes)}` : 'Unknown'} warn={freeShare !== null && freeShare < 0.05} />
          <Row label="Panel's own files" value={`${bytesLabel(storage.ownBytes)} in ${storage.files.length} files`} />
          {storage.files.slice(0, 3).map((file) => <Row key={file.name} label={file.name} value={bytesLabel(file.bytes)} />)}
        </dl>
      </GlassCard>
      <GlassCard className="system-card is-wide">
        <h3><Timer aria-hidden="true" /> Background jobs</h3>
        <dl className="system-loops">
          {loops.map((loop) => <Row key={loop.name} label={loop.label} value={loop.late ? `Late, last ran ${agoLabel(loop.lastRun).toLowerCase()}` : agoLabel(loop.lastRun)} warn={loop.late} />)}
        </dl>
      </GlassCard>
    </div>
  )
}

function Updates({ report }: { report: SystemReport }) {
  if (!report.updates.length) return <EmptyState icon={<CheckCircle2 />} title="Everything is up to date" />
  return (
    <PagedList className="system-list glass" label="Updates waiting" items={report.updates} render={(update) => (
        <li key={update.entityId}>
          <Download aria-hidden="true" />
          <span className="system-list-name">{update.name}</span>
          <span className="system-list-kind">{update.kind === 'system' ? 'Home Assistant' : update.kind === 'firmware' ? 'Firmware' : 'Add-on or card'}</span>
          <span className="system-list-value">{update.installed ?? '?'} → {update.latest ?? '?'}</span>
        </li>
    )} />
  )
}

function Devices({ report }: { report: SystemReport }) {
  const { recent, longOffline } = report.offline
  return (
    <div className="system-columns">
      <section className="system-column" aria-label="Devices offline">
        <h3><WifiOff aria-hidden="true" /> Offline {recent.length ? `(${recent.length})` : ''}</h3>
        {recent.length ? (
          <PagedList className="system-list glass" label="Devices offline" items={recent} render={(row) => (
              <li key={row.key}>
                <span className="system-list-name">{tidyName(row.name)}</span>
                <span className="system-list-kind">{row.reason === 'disconnected' ? 'Not connected' : row.onDashboard ? 'On the dashboard' : 'Not responding'}</span>
                <span className="system-list-value">{row.since ? `since ${agoLabel(row.since).toLowerCase()}` : ''}</span>
              </li>
          )} />
        ) : <EmptyState size="compact" icon={<CheckCircle2 />} title="Every device is answering" />}
        {longOffline.length > 0 && (
          <p className="system-hint">{longOffline.length} more {longOffline.length === 1 ? 'device has' : 'devices have'} been offline over a week: {longOffline.slice(0, 6).map((row) => tidyName(row.name)).join(', ')}{longOffline.length > 6 ? '…' : ''}. Remove them in Home Assistant if they are gone for good.</p>
        )}
      </section>
      <section className="system-column" aria-label="Low batteries">
        <h3><BatteryLow aria-hidden="true" /> Low batteries {report.batteries.length ? `(${report.batteries.length})` : ''}</h3>
        {report.batteries.length ? (
          <PagedList className="system-list glass" label="Low batteries" items={report.batteries} render={(row) => (
              <li key={row.entityId} className={row.level !== null && row.level <= 10 ? 'is-danger' : ''}>
                <span className="system-list-name">{tidyName(row.name)}</span>
                <span className="system-list-value">{row.level !== null ? `${Math.round(row.level)}%` : 'Low'}</span>
              </li>
          )} />
        ) : <EmptyState size="compact" icon={<CheckCircle2 />} title="No batteries below 20%" />}
      </section>
    </div>
  )
}

interface SystemViewProps {
  /** The screen shown, as an index into SYSTEM_TABS; the shell keeps it so rotation and the URL follow. */
  slide?: number
  onSelectSlide?: (index: number) => void
}

export function SystemView({ slide, onSelectSlide }: SystemViewProps) {
  const { report, error, load } = useSystemReport()
  // Kept here when the shell does not keep it (a page shown on its own).
  const [ownSlide, setOwnSlide] = useState(0)
  const current = onSelectSlide ? slide ?? 0 : ownSlide
  const tab: SystemTab = SYSTEM_TABS[Math.max(0, Math.min(current, SYSTEM_TABS.length - 1))]
  const setTab = (next: SystemTab) => (onSelectSlide ?? setOwnSlide)(SYSTEM_TABS.indexOf(next))

  if (!report) {
    return error ? <InlineError message={error} onRetry={() => void load(true)} size="default" /> : <LoadingState label="Checking the system" />
  }

  const badges = tabBadges(report)
  const count = report.attention.length
  const tone: Tone = count === 0 ? 'good' : report.attention.some((item) => item.id === 'connection' || item.id === 'disk') ? 'danger' : 'warn'

  return (
    <section className="system-view" aria-label="System">
      <PageFrame
        icon={count ? <AlertTriangle /> : <CheckCircle2 />}
        eyebrow="System"
        title={report.headline}
        tone={tone}
        meta={`Checked ${agoLabel(report.checkedAt).toLowerCase()}`}
        actions={<button type="button" className="system-refresh" onClick={() => void load(true)} aria-label="Check again"><RotateCw aria-hidden="true" /> Check again</button>}
      />
      {error && <InlineError message="Could not refresh; showing the last check." />}
      {count > 0 && (
        <ul className="system-attention" aria-label="Needs attention">
          {report.attention.map((item) => (
            <li key={item.id}>
              <button type="button" className="glass-pill" onClick={() => setTab(attentionTab(item))}><Cpu aria-hidden="true" /> {item.text}</button>
            </li>
          ))}
        </ul>
      )}
      <div className="system-panel" id="system-panel" role="tabpanel" aria-labelledby={`system-tab-${tab}`}>
        {tab === 'overview' ? <Overview report={report} /> : tab === 'storage' ? <Storage report={report} /> : tab === 'updates' ? <Updates report={report} /> : <Devices report={report} />}
      </div>
      <TabPager
        label="System pages"
        idPrefix="system"
        active={tab}
        onChange={(id) => setTab(id as SystemTab)}
        tabs={[
          { id: 'overview', label: 'Overview', badge: badges.overview, tone: 'danger' },
          { id: 'storage', label: 'Storage & jobs', badge: badges.storage },
          { id: 'updates', label: `Updates${report.updates.length ? ` (${report.updates.length})` : ''}`, badge: 0 },
          { id: 'devices', label: 'Devices', badge: report.offline.recent.length + report.batteries.length },
        ]}
      />
    </section>
  )
}

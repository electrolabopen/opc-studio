import { useState } from 'react'
import { ICON } from '../../icons'
import { Copy, Play, RefreshCw, Square } from 'lucide-react'
import { api } from '../../api/client'
import { displayEndpoint, formatTimestamp, formatValue } from '../../format'
import { useT } from '../../i18n'
import { useStudio } from '../../store'
import { BottomPanel, LogTable } from '../BottomPanel'
import { Split } from '../Split'
import { EmptyState, ErrorLine, StatusChip } from '../ui'
import { AddressTree } from './AddressTree'
import { NodeEditor } from './NodeEditor'
import { ServerSettings } from './ServerSettings'

function ServerBar() {
  const t = useT()
  const server = useStudio((s) => s.server)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  if (!server) return null
  const endpoint = displayEndpoint(server.endpoint)

  const run = async (op: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await op()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="server-bar">
      <span className="section-label">{t('server.title')}</span>
      {server.running ? (
        <button type="button" className="btn" disabled={busy} onClick={() => void run(api.stopServer)}>
          <Square {...ICON} aria-hidden />
          {t('server.stop')}
        </button>
      ) : (
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void run(api.startServer)}>
          <Play {...ICON} aria-hidden />
          {t('server.start')}
        </button>
      )}
      <span className={`dot${server.running ? ' live' : server.error ? ' bad' : ''}`} aria-hidden />
      <span>{server.running ? t('server.running') : t('server.stopped')}</span>
      <span className="field-label">{t('server.endpoint')}</span>
      <span className="mono endpoint-text">{endpoint}</span>
      {endpoint !== server.endpoint && <span className="field-help">({server.endpoint.replace(/^opc\.tcp:\/\//, '').replace(/\/$/, '')}: {t('server.allInterfaces')})</span>}
      <button
        type="button"
        className="icon-btn"
        title={copied ? t('server.copied') : t('server.copy')}
        aria-label={t('server.copy')}
        onClick={() => {
          void navigator.clipboard?.writeText(endpoint)
          setCopied(true)
          setTimeout(() => setCopied(false), 1200)
        }}
      >
        <Copy {...ICON} aria-hidden />
      </button>
      {server.running && <span className="field-help">{t('server.sessionsCount', { n: server.sessions.length })}</span>}
      {server.restart_required && (
        <span className="restart-note">
          {t('server.restartRequired')}
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void run(api.restartServer)}>
            <RefreshCw {...ICON} aria-hidden />
            {t('server.restart')}
          </button>
        </span>
      )}
      <ErrorLine error={error ?? (server.running ? null : server.error)} />
    </div>
  )
}

function SessionsTable() {
  const t = useT()
  const server = useStudio((s) => s.server)
  const utc = useStudio((s) => s.prefs.utc)
  if (!server?.running) return <EmptyState>{t('sessions.stopped')}</EmptyState>
  if (server.sessions.length === 0)
    return <EmptyState>{t('sessions.empty', { endpoint: displayEndpoint(server.endpoint) })}</EmptyState>
  return (
    <table className="grid">
      <thead>
        <tr>
          <th>{t('sessions.id')}</th>
          <th>{t('sessions.client')}</th>
          <th>{t('sessions.user')}</th>
          <th>{t('sessions.state')}</th>
          <th className="col-time">{t('sessions.since')}</th>
        </tr>
      </thead>
      <tbody>
        {server.sessions.map((s) => (
          <tr key={s.session_id}>
            <td className="mono">{s.session_id}</td>
            <td className="mono">{s.client}</td>
            <td>{s.user ?? t('sessions.anonymous')}</td>
            <td>{s.state}</td>
            <td className="mono">{formatTimestamp(s.connected_at, utc)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function WritesTable() {
  const t = useT()
  const writes = useStudio((s) => s.writes)
  const utc = useStudio((s) => s.prefs.utc)
  if (writes.length === 0) return <EmptyState>{t('writes.empty')}</EmptyState>
  return (
    <table className="grid">
      <thead>
        <tr>
          <th className="col-time">{t('writes.time')}</th>
          <th>{t('writes.node')}</th>
          <th>{t('writes.value')}</th>
          <th>{t('writes.status')}</th>
          <th>{t('writes.user')}</th>
        </tr>
      </thead>
      <tbody>
        {writes.map((w, i) => (
          <tr key={`${w.time}-${i}`}>
            <td className="mono">{formatTimestamp(w.time, utc)}</td>
            <td className="mono">{w.node_id}</td>
            <td className="mono">{formatValue(w.value)}</td>
            <td>
              <StatusChip status={w.status} />
            </td>
            <td>{w.user ?? t('sessions.anonymous')}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function ServerView() {
  const t = useT()
  const nodes = useStudio((s) => s.nodes)
  const selected = useStudio((s) => s.selectedNode)
  const sessions = useStudio((s) => s.server?.sessions.length ?? 0)
  const writes = useStudio((s) => s.writes.length)
  const [tab, setTab] = useState('sessions')
  const [collapsed, setCollapsed] = useState(false)
  const node = nodes.find((n) => n.id === selected)

  return (
    <div className="view">
      <ServerBar />
      <Split direction="row" initial={360} min={240} max={720} storageKey="server-tree">
        <AddressTree />
        <Split
          direction="column"
          fixed="second"
          initial={220}
          min={90}
          max={600}
          storageKey="server-bottom"
          collapsed={collapsed}
          collapsedSize={30}
        >
          {node ? <NodeEditor key={node.id} node={node} /> : <ServerSettings />}
          <BottomPanel
            active={tab}
            onActive={setTab}
            collapsed={collapsed}
            onCollapsed={setCollapsed}
            tabs={[
              { id: 'sessions', label: t('bottom.sessions'), count: sessions, content: <SessionsTable /> },
              { id: 'writes', label: t('bottom.writes'), count: writes, content: <WritesTable /> },
              { id: 'log', label: t('bottom.log'), content: <LogTable source="server" /> },
            ]}
          />
        </Split>
      </Split>
    </div>
  )
}

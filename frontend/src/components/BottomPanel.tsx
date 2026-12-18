import type { ReactNode } from 'react'
import { ChevronDown, ChevronUp } from 'lucide-react'
import type { LogEntry } from '../api/types'
import { formatTimestamp } from '../format'
import { useT } from '../i18n'
import { useStudio } from '../store'
import { EmptyState, IconButton } from './ui'

export interface PanelTab {
  id: string
  label: string
  count?: number
  content: ReactNode
}

/** Tabs along the bottom of a view; the whole panel collapses to its tab strip. */
export function BottomPanel({
  tabs,
  active,
  onActive,
  collapsed,
  onCollapsed,
}: {
  tabs: PanelTab[]
  active: string
  onActive: (id: string) => void
  collapsed: boolean
  onCollapsed: (collapsed: boolean) => void
}) {
  const t = useT()
  const current = tabs.find((tab) => tab.id === active) ?? tabs[0]
  return (
    <section className="bottom-panel">
      <div className="bottom-tabs" role="tablist">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={tab.id === current.id}
            className={`bottom-tab${tab.id === current.id ? ' active' : ''}`}
            onClick={() => {
              onActive(tab.id)
              onCollapsed(false)
            }}
          >
            {tab.label}
            {tab.count !== undefined && <span className="count mono">{tab.count}</span>}
          </button>
        ))}
        <div className="spacer" />
        <IconButton
          icon={collapsed ? ChevronUp : ChevronDown}
          label={collapsed ? t('bottom.expand') : t('bottom.collapse')}
          onClick={() => onCollapsed(!collapsed)}
        />
      </div>
      {!collapsed && (
        <div className="bottom-body" role="tabpanel">
          {current.content}
        </div>
      )}
    </section>
  )
}

export function LogTable({ source }: { source?: LogEntry['source'] }) {
  const t = useT()
  const log = useStudio((s) => s.log)
  const utc = useStudio((s) => s.prefs.utc)
  const rows = source ? log.filter((e) => e.source === source) : log
  if (rows.length === 0) return <EmptyState>{t('log.empty')}</EmptyState>
  return (
    <table className="grid">
      <thead>
        <tr>
          <th className="col-time">{t('log.time')}</th>
          <th className="narrow">{t('log.source')}</th>
          <th>{t('log.message')}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((e, i) => (
          <tr key={`${e.time}-${i}`} className={`log-${e.level}`}>
            <td className="mono">{formatTimestamp(e.time, utc)}</td>
            <td>{e.source}</td>
            <td>
              {e.level !== 'info' && <span className={`chip chip-${e.level === 'error' ? 'bad' : 'uncertain'}`}>{e.level}</span>}{' '}
              {e.message}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

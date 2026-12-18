import { useState } from 'react'
import { Trash2 } from 'lucide-react'
import { api } from '../../api/client'
import { COLORS, MAX_SERIES } from '../../chart'
import { formatTimestamp, numericValue } from '../../format'
import { useT } from '../../i18n'
import { useStudio } from '../../store'
import { EmptyState, ErrorLine, FlashValue, IconButton, SectionLabel, StatusChip } from '../ui'

const SAMPLING_OPTIONS = [0, 100, 250, 500, 1000, 2000, 5000, 10000]

/** The live table of monitored items (Data Access view). */
export function ItemsTable() {
  const t = useT()
  const items = useStudio((s) => s.items)
  const profiles = useStudio((s) => s.profiles)
  const plotted = useStudio((s) => s.plotted)
  const setPlotted = useStudio((s) => s.setPlotted)
  const utc = useStudio((s) => s.prefs.utc)
  const [error, setError] = useState<string | null>(null)
  const name = (id: string) => profiles.find((p) => p.id === id)?.name ?? id
  const multi = new Set(items.map((i) => i.connection_id)).size > 1

  const run = async (op: () => Promise<unknown>) => {
    setError(null)
    try {
      await op()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const togglePlot = (id: string) =>
    setPlotted(plotted.includes(id) ? plotted.filter((p) => p !== id) : [...plotted, id])

  return (
    <section className="panel" aria-label={t('items.title')}>
      <SectionLabel right={<span className="mono header-meta">{items.length}</span>}>{t('items.title')}</SectionLabel>
      <ErrorLine error={error} />
      <div className="panel-body">
        {items.length === 0 ? (
          <EmptyState>{t('items.empty')}</EmptyState>
        ) : (
          <table className="grid items">
            <thead>
              <tr>
                <th className="narrow" title={t('items.plot')}>
                  <span className="sr-only">{t('items.plot')}</span>
                </th>
                <th>{t('items.name')}</th>
                <th>{t('items.nodeId')}</th>
                <th>{t('items.dataType')}</th>
                <th className="col-value">{t('items.value')}</th>
                <th>{t('items.status')}</th>
                <th className="col-time">{t('items.source')}</th>
                <th className="col-time">{t('items.serverTs')}</th>
                <th>{t('items.sampling')}</th>
                <th className="narrow" />
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const index = plotted.indexOf(item.id)
                const plottable = numericValue(item.value) !== null || index >= 0
                return (
                  <tr key={item.id}>
                    <td>
                      <label className="plot-check" title={t('items.plot')}>
                        <input
                          type="checkbox"
                          aria-label={`${t('items.plot')} ${item.display_name || item.node_id}`}
                          checked={index >= 0}
                          disabled={!plottable || (index < 0 && plotted.length >= MAX_SERIES)}
                          onChange={() => togglePlot(item.id)}
                        />
                        <span
                          className="swatch"
                          style={{ background: index >= 0 ? COLORS[index % COLORS.length] : 'transparent' }}
                        />
                      </label>
                    </td>
                    <td title={name(item.connection_id)}>
                      {item.display_name || item.node_id}
                      {multi && <span className="subtle"> · {name(item.connection_id)}</span>}
                    </td>
                    <td className="mono">{item.node_id}</td>
                    <td className="mono">{item.data_type ?? ''}</td>
                    <td className="col-value">
                      <FlashValue value={item.value} />
                    </td>
                    <td>
                      <StatusChip status={item.status} />
                    </td>
                    <td className="mono">{formatTimestamp(item.source_timestamp, utc)}</td>
                    <td className="mono">{formatTimestamp(item.server_timestamp, utc)}</td>
                    <td>
                      <select
                        className="cell-select mono"
                        aria-label={t('items.sampling')}
                        value={item.sampling_interval_ms}
                        onChange={(e) => void run(() => api.patchItem(item.id, Number(e.target.value)))}
                      >
                        {[...new Set([...SAMPLING_OPTIONS, item.sampling_interval_ms])]
                          .sort((a, b) => a - b)
                          .map((ms) => (
                            <option key={ms} value={ms}>
                              {ms} ms
                            </option>
                          ))}
                      </select>
                    </td>
                    <td>
                      <IconButton icon={Trash2} label={t('items.remove')} onClick={() => void run(() => api.deleteItem(item.id))} />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </div>
    </section>
  )
}

import { useEffect, useMemo, useRef, useState } from 'react'
import { ICON } from '../../icons'
import uPlot from 'uplot'
import 'uplot/dist/uPlot.min.css'
import { Download, Eraser, Pause, Play } from 'lucide-react'
import { COLORS, SPANS, alignSeries, alignedToCsv, type Aligned } from '../../chart'
import { downloadText, fileTimestamp, formatNumber } from '../../format'
import { useT } from '../../i18n'
import { useStudio } from '../../store'
import { EmptyState } from '../ui'

/** How often the time axis slides when no new samples arrive. */
const TICK_MS = 500

function cssVar(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value || fallback
}

/** Trend of the monitored items ticked "Plot", with pause, zoom and CSV export. */
export function TrendChart() {
  const t = useT()
  const plotted = useStudio((s) => s.plotted)
  const items = useStudio((s) => s.items)
  const history = useStudio((s) => s.history)
  const clearHistory = useStudio((s) => s.clearHistory)
  const theme = useStudio((s) => s.prefs.theme)
  const utc = useStudio((s) => s.prefs.utc)
  const [span, setSpan] = useState(60)
  const [now, setNow] = useState(() => Date.now() / 1000)
  const [frozen, setFrozen] = useState<{ data: Aligned; from: number; to: number } | null>(null)
  const plotRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<uPlot | null>(null)

  // The plotted items that still exist. Item values change many times a second, the
  // layout (which items, in which order) rarely: only the layout rebuilds the chart.
  const itemIds = items.map((i) => i.id).join(' ')
  const layout = useMemo(() => {
    const ids = new Set(itemIds.split(' '))
    return plotted.filter((id) => ids.has(id)).join(' ')
  }, [plotted, itemIds])
  const ids = useMemo(() => (layout ? layout.split(' ') : []), [layout])
  const series = ids.map((id, i) => ({ id, item: items.find((it) => it.id === id), color: COLORS[i % COLORS.length] }))

  const live = useMemo(() => {
    const buffers = ids.map((id) => history[id] ?? [])
    const to = Math.max(now, ...buffers.map((b) => b[b.length - 1]?.t ?? 0))
    const from = to - span
    return { data: alignSeries(buffers, from), from, to }
  }, [ids, history, span, now])
  const view = frozen ?? live

  useEffect(() => {
    if (frozen) return
    const timer = setInterval(() => setNow(Date.now() / 1000), TICK_MS)
    return () => clearInterval(timer)
  }, [frozen])

  // What the uPlot instance and its hooks read; kept current after every render.
  const latest = useRef({ view, series })
  useEffect(() => {
    latest.current = { view, series }
  })

  // A new uPlot per series layout, theme or time zone; data goes through setData.
  useEffect(() => {
    const el = plotRef.current
    const { series } = latest.current
    if (!el || ids.length === 0) return
    const ink = cssVar('--ink-muted', '#4a5568')
    const grid = { stroke: cssVar('--grid', '#e3e8f0'), width: 1 }
    const chart = new uPlot(
      {
        width: el.clientWidth || 600,
        height: el.clientHeight || 180,
        tzDate: utc ? (ts) => uPlot.tzDate(new Date(ts * 1000), 'Etc/UTC') : undefined,
        legend: { show: false },
        cursor: { drag: { x: true, y: false } },
        scales: { x: { time: true } },
        axes: [
          { stroke: ink, grid, ticks: grid, font: '11px "IBM Plex Mono", monospace' },
          { stroke: ink, grid, ticks: grid, size: 64, font: '11px "IBM Plex Mono", monospace' },
        ],
        series: [
          {},
          ...series.map((s) => ({
            label: s.item?.display_name || s.item?.node_id,
            stroke: s.color,
            width: 1.5,
            paths: s.item?.data_type === 'Boolean' ? uPlot.paths.stepped?.({ align: 1 }) : undefined,
          })),
        ],
        hooks: {
          setSelect: [(u) => u.select.width > 0 && setFrozen((f) => f ?? latest.current.view)],
        },
      },
      latest.current.view.data as uPlot.AlignedData,
      el,
    )
    chartRef.current = chart
    const resize = new ResizeObserver(() => chart.setSize({ width: el.clientWidth, height: el.clientHeight }))
    resize.observe(el)
    return () => {
      resize.disconnect()
      chart.destroy()
      chartRef.current = null
    }
  }, [ids, theme, utc])

  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    chart.setData(view.data as uPlot.AlignedData, false)
    chart.setScale('x', { min: view.from, max: view.to })
  }, [view])

  if (series.length === 0) return <EmptyState>{t('trend.empty')}</EmptyState>

  const lastValue = (column: (number | null | undefined)[]) => {
    for (let i = column.length - 1; i >= 0; i--) if (column[i] !== undefined) return column[i]
    return null
  }

  return (
    <div className="trend">
      <div className="trend-tools">
        <label className="inline-label">
          {t('trend.span')}
          <select value={span} onChange={(e) => setSpan(Number(e.target.value))}>
            {SPANS.map((s) => (
              <option key={s.seconds} value={s.seconds}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="btn" onClick={() => setFrozen(frozen ? null : view)}>
          {frozen ? <Play {...ICON} aria-hidden /> : <Pause {...ICON} aria-hidden />}
          {frozen ? t('trend.resume') : t('trend.pause')}
        </button>
        <button type="button" className="btn" onClick={() => clearHistory()}>
          <Eraser {...ICON} aria-hidden />
          {t('trend.clear')}
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => {
            const labels = series.map((s) => s.item?.display_name || s.item?.node_id || s.id)
            const all = alignSeries(series.map((s) => history[s.id] ?? []))
            downloadText(`trend-${fileTimestamp()}.csv`, alignedToCsv(labels, all, view.from), 'text/csv')
          }}
        >
          <Download {...ICON} aria-hidden />
          {t('trend.csv')}
        </button>
        <div className="legend">
          {series.map((s, i) => {
            const v = lastValue(view.data[i + 1] ?? [])
            return (
              <span key={s.id} className="legend-item">
                <span className="swatch" style={{ background: s.color }} />
                {s.item?.display_name || s.item?.node_id}
                <span className="mono">{v === null || v === undefined ? '—' : formatNumber(v)}</span>
              </span>
            )
          })}
        </div>
      </div>
      <div ref={plotRef} className="plot" />
    </div>
  )
}

/** Trend of monitored items: sample buffers, aligned data for uPlot and CSV export. */

/** A sample; ``v`` is null when the item had a bad StatusCode or no number. */
export interface Sample {
  /** Unix time in seconds. */
  t: number
  v: number | null
}

/** Most series on the chart at once; beyond this it stops being readable. */
export const MAX_SERIES = 8
/** History kept per series, whatever the time span shown. */
export const MAX_AGE_S = 3600
/** Hard cap per series: an hour at 100 ms is 36 000 samples. */
export const MAX_SAMPLES = 40_000

export const SPANS: { seconds: number; label: string }[] = [
  { seconds: 30, label: '30 s' },
  { seconds: 60, label: '1 min' },
  { seconds: 300, label: '5 min' },
  { seconds: 900, label: '15 min' },
  { seconds: 3600, label: '1 h' },
]

/** Distinct on light and dark backgrounds; the first one is the PYCMATECH blue. */
export const COLORS = [
  '#0053FF',
  '#00A88F',
  '#E08A00',
  '#D6336C',
  '#7048E8',
  '#2B8A3E',
  '#1098AD',
  '#5C5F66',
]

/**
 * Append in place and drop what is too old. Trimming waits until there is a little
 * slack so that appending stays cheap.
 */
export function appendSample(buffer: Sample[], sample: Sample): void {
  const last = buffer[buffer.length - 1]
  if (last && sample.t < last.t) buffer.length = 0 // clock went back: start over
  buffer.push(sample)
  const oldest = sample.t - MAX_AGE_S
  if (buffer.length > MAX_SAMPLES * 1.1 || buffer[0].t < oldest - 60) {
    let drop = Math.max(0, buffer.length - MAX_SAMPLES)
    while (drop < buffer.length && buffer[drop].t < oldest) drop++
    buffer.splice(0, drop)
  }
}

/** Index of the first sample at or after ``t`` (binary search). */
function firstAtOrAfter(buffer: Sample[], t: number): number {
  let lo = 0
  let hi = buffer.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (buffer[mid].t < t) lo = mid + 1
    else hi = mid
  }
  return lo
}

/** uPlot's aligned data: a shared time axis, then one value array per series. */
export type Aligned = [number[], ...(number | null | undefined)[][]]

/**
 * Merge per-series samples onto one sorted time axis. Items are notified at different
 * instants, so a series has ``undefined`` where another one sampled (uPlot draws
 * across it) and ``null`` where the value was bad (uPlot breaks the line). One sample
 * before ``from`` is kept so lines enter from the left edge.
 */
export function alignSeries(buffers: Sample[][], from = -Infinity): Aligned {
  const pos = buffers.map((b) => Math.max(0, firstAtOrAfter(b, from) - 1))
  const times: number[] = []
  const columns: (number | null | undefined)[][] = buffers.map(() => [])
  for (;;) {
    let t = Infinity
    buffers.forEach((b, i) => {
      if (pos[i] < b.length && b[pos[i]].t < t) t = b[pos[i]].t
    })
    if (t === Infinity) break
    times.push(t)
    buffers.forEach((b, i) => {
      if (pos[i] < b.length && b[pos[i]].t === t) columns[i].push(b[pos[i]++].v)
      else columns[i].push(undefined)
    })
  }
  return [times, ...columns]
}

const csvField = (s: string) => (/[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s)

/**
 * Aligned samples as CSV: ISO time, Unix time, one column per series. A series without
 * a sample at that instant repeats its last value (it was the value at that time).
 */
export function alignedToCsv(labels: string[], data: Aligned, from = -Infinity): string {
  const [times, ...columns] = data
  const lines = [['time', 'unix_s', ...labels].map(csvField).join(',')]
  const last: (number | null | undefined)[] = columns.map(() => undefined)
  times.forEach((t, i) => {
    columns.forEach((c, j) => {
      if (c[i] !== undefined) last[j] = c[i]
    })
    if (t < from) return
    const values = last.map((v) => (v === null || v === undefined ? '' : String(v)))
    lines.push([new Date(t * 1000).toISOString(), t.toFixed(3), ...values].join(','))
  })
  return lines.join('\n') + '\n'
}

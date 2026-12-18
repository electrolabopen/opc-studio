import type { Scalar, Status } from './api/types'

const pad = (n: number, w = 2) => String(n).padStart(w, '0')

/**
 * ISO 8601 with milliseconds, in UTC (``Z``) or in the browser's local time (with its
 * offset). Timestamps come from the backend as UTC ISO strings.
 */
export function formatTimestamp(iso: string | null | undefined, utc: boolean): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  if (utc) return d.toISOString()
  const offset = -d.getTimezoneOffset()
  const sign = offset >= 0 ? '+' : '-'
  const abs = Math.abs(offset)
  return (
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` +
    `T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}` +
    `.${pad(d.getMilliseconds(), 3)}${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`
  )
}

/** Up to 7 significant digits (Float precision), without trailing zeros. */
export function formatNumber(v: number): string {
  if (Number.isInteger(v)) return String(v)
  return String(Number(v.toPrecision(7)))
}

/** Any value from the server, as one line of text. */
export function formatValue(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'number') return formatNumber(value)
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return `[${value.map(formatValue).join(', ')}]`
  return JSON.stringify(value)
}

/** What goes in an input to edit ``value``. */
export function valueToInput(value: Scalar): string {
  return value === null ? '' : typeof value === 'number' ? formatNumber(value) : String(value)
}

export function statusClass(status: Status | null | undefined): string {
  if (!status) return 'chip'
  return `chip chip-${status.severity}`
}

/** A sample value for the trend: numbers, and Booleans as 0/1. */
export function numericValue(value: unknown): number | null {
  if (typeof value === 'boolean') return value ? 1 : 0
  if (typeof value === 'number' && Number.isFinite(value)) return value
  return null
}

/** Download text as a file. */
export function downloadText(name: string, text: string, type = 'text/plain'): void {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** 20261218-143005: for file names. */
export function fileTimestamp(d = new Date()): string {
  return (
    `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-` +
    `${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`
  )
}

/**
 * The endpoint a client on the network would use. When the server listens on every
 * interface, the browser's own host name is the best guess of how to reach it.
 */
export function displayEndpoint(endpoint: string): string {
  const m = /^opc\.tcp:\/\/(0\.0\.0\.0|\[::\]|::)(:\d+)?(\/.*)?$/.exec(endpoint)
  if (!m || typeof location === 'undefined') return endpoint
  return `opc.tcp://${location.hostname || 'localhost'}${m[2] ?? ''}${m[3] ?? '/'}`
}

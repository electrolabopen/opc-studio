import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Check, RotateCcw, Save, type LucideIcon } from 'lucide-react'
import type { Status } from '../api/types'
import { formatValue, statusClass } from '../format'
import { ICON } from '../icons'
import { useT } from '../i18n'

export function IconButton({
  icon: Icon,
  label,
  onClick,
  disabled,
  shortcut,
  active,
}: {
  icon: LucideIcon
  label: string
  onClick: () => void
  disabled?: boolean
  shortcut?: string
  active?: boolean
}) {
  const title = shortcut ? `${label} (${shortcut})` : label
  return (
    <button
      type="button"
      className={`icon-btn${active ? ' active' : ''}`}
      title={title}
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
    >
      <Icon {...ICON} aria-hidden />
    </button>
  )
}

export function SectionLabel({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="section-head">
      <h2 className="section-label">{children}</h2>
      {right && <div className="section-tools">{right}</div>}
    </div>
  )
}

/** StatusCode chip: the name, and the full description in a tooltip. */
export function StatusChip({ status }: { status: Status | null | undefined }) {
  if (!status) return null
  const title = status.doc ? `${status.name} (0x${status.code.toString(16).toUpperCase().padStart(8, '0')}): ${status.doc}` : status.name
  return (
    <span className={statusClass(status)} title={title}>
      {status.name}
    </span>
  )
}

/** A value that flashes teal for 300 ms whenever it changes. */
export function FlashValue({ value, className = '' }: { value: unknown; className?: string }) {
  const text = formatValue(value)
  const previous = useRef(text)
  const [flash, setFlash] = useState(0)
  useEffect(() => {
    if (previous.current !== text) {
      previous.current = text
      setFlash((n) => n + 1)
    }
  }, [text])
  return (
    <span key={flash} className={`mono value${flash ? ' flash' : ''} ${className}`} title={text}>
      {text}
    </span>
  )
}

export function EmptyState({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="empty">
      <p>{children}</p>
      {actions && <div className="empty-actions">{actions}</div>}
    </div>
  )
}

export function Field({
  label,
  children,
  help,
  wide,
}: {
  label: string
  children: ReactNode
  help?: ReactNode
  wide?: boolean
}) {
  return (
    <label className={`field${wide ? ' wide' : ''}`}>
      <span className="field-label">{label}</span>
      {children}
      {help && <span className="field-help">{help}</span>}
    </label>
  )
}

export function ErrorLine({ error }: { error: string | null }) {
  if (!error) return null
  return (
    <p className="error-line" role="alert">
      {error}
    </p>
  )
}

export function DataTypeTag({ type }: { type: string | null | undefined }) {
  if (!type) return null
  return <span className="type-tag mono">{type}</span>
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="kbd">{children}</kbd>
}

/**
 * Discard / Save for an editor, with one visible state at a time: saving, unsaved
 * changes, or saved (for two seconds after a successful save). Save is disabled, and
 * looks it, while there is nothing to save.
 */
export function SaveBar({
  dirty,
  saving,
  saved,
  onSave,
  onDiscard,
}: {
  dirty: boolean
  saving: boolean
  saved: boolean
  onSave: () => void
  onDiscard: () => void
}) {
  const t = useT()
  const status = saving ? (
    <span className="save-status">{t('node.saving')}</span>
  ) : dirty ? (
    <span className="save-status dirty">{t('node.unsaved')}</span>
  ) : saved ? (
    <span className="save-status saved">
      <Check {...ICON} aria-hidden />
      {t('node.saved')}
    </span>
  ) : null
  return (
    <>
      <span role="status" aria-live="polite">
        {status}
      </span>
      <button type="button" className="btn" disabled={!dirty || saving} onClick={onDiscard}>
        <RotateCcw {...ICON} aria-hidden />
        {t('node.discard')}
      </button>
      <button
        type="button"
        className="btn btn-primary"
        disabled={!dirty || saving}
        aria-keyshortcuts="Control+S"
        onClick={onSave}
      >
        <Save {...ICON} aria-hidden />
        {saving ? t('node.saving') : t('node.save')} <Kbd>Ctrl+S</Kbd>
      </button>
    </>
  )
}

import { useCallback, useRef, useState, type ReactNode } from 'react'

function loadSize(key: string, fallback: number): number {
  try {
    const v = Number(localStorage.getItem(`opc-studio.split.${key}`))
    return Number.isFinite(v) && v > 0 ? v : fallback
  } catch {
    return fallback
  }
}

/**
 * Two panes with a draggable 1 px divider. ``size`` is the width (``row``) or height
 * (``column``) of the ``fixed`` pane in pixels; it is remembered per ``storageKey``.
 * With ``collapsed`` the fixed pane shrinks to its header (``collapsedSize``).
 */
export function Split({
  direction,
  fixed = 'first',
  initial,
  min = 120,
  max = 900,
  storageKey,
  collapsed = false,
  collapsedSize = 28,
  children,
}: {
  direction: 'row' | 'column'
  fixed?: 'first' | 'second'
  initial: number
  min?: number
  max?: number
  storageKey: string
  collapsed?: boolean
  collapsedSize?: number
  children: [ReactNode, ReactNode]
}) {
  const [size, setSize] = useState(() => loadSize(storageKey, initial))
  const container = useRef<HTMLDivElement>(null)

  const onPointerDown = useCallback(
    (event: React.PointerEvent<HTMLDivElement>) => {
      if (collapsed) return
      event.preventDefault()
      const el = container.current
      if (!el) return
      const rect = el.getBoundingClientRect()
      const target = event.currentTarget
      target.setPointerCapture(event.pointerId)
      let latest = size
      const move = (e: PointerEvent) => {
        const pos = direction === 'row' ? e.clientX - rect.left : e.clientY - rect.top
        const total = direction === 'row' ? rect.width : rect.height
        const raw = fixed === 'first' ? pos : total - pos
        latest = Math.round(Math.min(Math.max(raw, min), Math.min(max, total - min)))
        setSize(latest)
      }
      const up = () => {
        target.removeEventListener('pointermove', move)
        target.removeEventListener('pointerup', up)
        try {
          localStorage.setItem(`opc-studio.split.${storageKey}`, String(latest))
        } catch {
          // not remembered
        }
      }
      target.addEventListener('pointermove', move)
      target.addEventListener('pointerup', up)
    },
    [collapsed, direction, fixed, max, min, size, storageKey],
  )

  const onKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const grow = direction === 'row' ? 'ArrowRight' : 'ArrowDown'
    const shrink = direction === 'row' ? 'ArrowLeft' : 'ArrowUp'
    if (event.key !== grow && event.key !== shrink) return
    event.preventDefault()
    const delta = (event.key === grow ? 16 : -16) * (fixed === 'first' ? 1 : -1)
    setSize((s) => Math.min(Math.max(s + delta, min), max))
  }

  const fixedSize = collapsed ? collapsedSize : size
  const style = { flexBasis: fixedSize, flexGrow: 0, flexShrink: 0 }
  const [a, b] = children
  return (
    <div ref={container} className={`split split-${direction}`}>
      <div className="pane" style={fixed === 'first' ? style : undefined}>
        {a}
      </div>
      <div
        className={`divider${collapsed ? ' disabled' : ''}`}
        role="separator"
        aria-orientation={direction === 'row' ? 'vertical' : 'horizontal'}
        tabIndex={collapsed ? -1 : 0}
        onPointerDown={onPointerDown}
        onKeyDown={onKeyDown}
      />
      <div className="pane" style={fixed === 'second' ? style : undefined}>
        {b}
      </div>
    </div>
  )
}

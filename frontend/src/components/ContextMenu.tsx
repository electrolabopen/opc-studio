import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ICON } from '../icons'
import type { LucideIcon } from 'lucide-react'

export interface MenuItem {
  label: string
  icon?: LucideIcon
  shortcut?: string
  disabled?: boolean
  danger?: boolean
  onSelect: () => void
}

export type MenuEntry = MenuItem | 'separator'

export interface MenuState {
  x: number
  y: number
  items: MenuEntry[]
}

/** Right-click menu: arrow keys, Enter, Escape; shortcuts shown on the right. */
export function ContextMenu({ menu, onClose }: { menu: MenuState; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState({ x: menu.x, y: menu.y })
  const enabled = menu.items
    .map((item, i) => (item !== 'separator' && !item.disabled ? i : -1))
    .filter((i) => i >= 0)
  const [active, setActive] = useState(enabled[0] ?? -1)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const { width, height } = el.getBoundingClientRect()
    setPos({
      x: Math.min(menu.x, window.innerWidth - width - 4),
      y: Math.min(menu.y, window.innerHeight - height - 4),
    })
    el.focus()
  }, [menu.x, menu.y])

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) onClose()
    }
    const blur = () => onClose()
    window.addEventListener('mousedown', close)
    window.addEventListener('blur', blur)
    window.addEventListener('resize', blur)
    return () => {
      window.removeEventListener('mousedown', close)
      window.removeEventListener('blur', blur)
      window.removeEventListener('resize', blur)
    }
  }, [onClose])

  const choose = (item: MenuEntry) => {
    if (item === 'separator' || item.disabled) return
    onClose()
    item.onSelect()
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    const at = enabled.indexOf(active)
    if (e.key === 'Escape') onClose()
    else if (e.key === 'ArrowDown') setActive(enabled[(at + 1) % enabled.length])
    else if (e.key === 'ArrowUp') setActive(enabled[(at - 1 + enabled.length) % enabled.length])
    else if (e.key === 'Enter' && active >= 0) choose(menu.items[active])
    else return
    e.preventDefault()
    e.stopPropagation()
  }

  return (
    <div
      ref={ref}
      className="context-menu"
      role="menu"
      tabIndex={-1}
      style={{ left: pos.x, top: pos.y }}
      onKeyDown={onKeyDown}
      onContextMenu={(e) => e.preventDefault()}
    >
      {menu.items.map((item, i) =>
        item === 'separator' ? (
          <div key={i} className="menu-sep" role="separator" />
        ) : (
          <button
            key={i}
            type="button"
            role="menuitem"
            className={`menu-item${i === active ? ' active' : ''}${item.danger ? ' danger' : ''}`}
            disabled={item.disabled}
            onMouseEnter={() => setActive(i)}
            onClick={() => choose(item)}
          >
            <span className="menu-icon">{item.icon && <item.icon {...ICON} aria-hidden />}</span>
            <span className="menu-label">{item.label}</span>
            {item.shortcut && <span className="menu-shortcut">{item.shortcut}</span>}
          </button>
        ),
      )}
    </div>
  )
}

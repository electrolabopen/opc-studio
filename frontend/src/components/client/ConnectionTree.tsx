import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ICON } from '../../icons'
import {
  Box,
  ChevronDown,
  ChevronRight,
  Copy,
  FileCode2,
  Folder,
  Info,
  Pencil,
  Plug,
  Plus,
  Radio,
  Server,
  Tag,
  Trash2,
  Unplug,
  Workflow,
  Zap,
} from 'lucide-react'
import { api } from '../../api/client'
import type { BrowseRef, Profile } from '../../api/types'
import { useT } from '../../i18n'
import { subscribe } from '../../actions'
import { useStudio } from '../../store'
import { ContextMenu, type MenuEntry, type MenuState } from '../ContextMenu'
import { Confirm } from '../Modal'
import { DataTypeTag, EmptyState, ErrorLine, IconButton, SectionLabel } from '../ui'
import { ConnectionDialog } from './ConnectionDialog'

const ROOT_NODE = 'i=84'
const OBJECTS = 'i=85'

type Row =
  | { kind: 'profile'; key: string; profile: Profile }
  | { kind: 'node'; key: string; conn: string; ref: BrowseRef; depth: number }
  | { kind: 'info'; key: string; depth: number; text: string; error?: boolean }

const key = (conn: string, nodeId: string) => `${conn}|${nodeId}`

function nodeIcon(nodeClass: string) {
  if (nodeClass === 'Variable') return Tag
  if (nodeClass === 'Method') return Workflow
  if (nodeClass.endsWith('Type')) return FileCode2
  if (nodeClass === 'Object') return Box
  return Folder
}

export function ConnectionTree() {
  const t = useT()
  const profiles = useStudio((s) => s.profiles)
  const connections = useStudio((s) => s.connections)
  const remote = useStudio((s) => s.remote)
  const selectRemote = useStudio((s) => s.selectRemote)
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [children, setChildren] = useState<Record<string, BrowseRef[] | 'loading' | { error: string }>>({})
  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [menu, setMenu] = useState<MenuState | null>(null)
  const [dialog, setDialog] = useState<{ profile?: Profile } | null>(null)
  const [confirm, setConfirm] = useState<Profile | null>(null)
  const [error, setError] = useState<string | null>(null)
  const treeRef = useRef<HTMLDivElement>(null)
  const wasConnected = useRef<Record<string, boolean>>({})

  const run = async (op: () => Promise<unknown>) => {
    setError(null)
    try {
      await op()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const load = useCallback(async (conn: string, nodeId: string) => {
    const k = key(conn, nodeId)
    setChildren((c) => ({ ...c, [k]: 'loading' }))
    try {
      const refs = await api.browse(conn, nodeId)
      setChildren((c) => ({ ...c, [k]: refs }))
    } catch (e) {
      setChildren((c) => ({ ...c, [k]: { error: e instanceof Error ? e.message : String(e) } }))
    }
  }, [])

  // On connect: open the profile and its Objects folder. On disconnect: forget the cache.
  useEffect(() => {
    for (const p of profiles) {
      const connected = connections[p.id]?.state === 'connected'
      const before = wasConnected.current[p.id] ?? false
      wasConnected.current[p.id] = connected
      if (connected && !before) {
        setExpanded((e) => new Set([...e, p.id, key(p.id, ROOT_NODE), key(p.id, OBJECTS)]))
        void load(p.id, ROOT_NODE)
        void load(p.id, OBJECTS)
      } else if (!connected && before) {
        setChildren((c) =>
          Object.fromEntries(Object.entries(c).filter(([k]) => !k.startsWith(`${p.id}|`))),
        )
      }
    }
  }, [profiles, connections, load])

  const rows = useMemo(() => {
    const out: Row[] = []
    const walk = (conn: string, nodeId: string, depth: number) => {
      const entry = children[key(conn, nodeId)]
      if (entry === undefined || entry === 'loading') {
        out.push({ kind: 'info', key: `${key(conn, nodeId)}#l`, depth, text: '…' })
        return
      }
      if ('error' in entry) {
        out.push({ kind: 'info', key: `${key(conn, nodeId)}#e`, depth, text: entry.error, error: true })
        return
      }
      if (entry.length === 0) {
        out.push({ kind: 'info', key: `${key(conn, nodeId)}#0`, depth, text: t('client.browseEmpty') })
        return
      }
      for (const ref of entry) {
        const k = key(conn, ref.node_id)
        out.push({ kind: 'node', key: k, conn, ref, depth })
        if (ref.expandable && expanded.has(k)) walk(conn, ref.node_id, depth + 1)
      }
    }
    for (const profile of profiles) {
      out.push({ kind: 'profile', key: profile.id, profile })
      if (expanded.has(profile.id) && connections[profile.id]?.state === 'connected') walk(profile.id, ROOT_NODE, 1)
    }
    return out
  }, [profiles, connections, children, expanded, t])

  const toggle = (k: string, conn?: string, nodeId?: string) => {
    const open = !expanded.has(k)
    setExpanded((e) => {
      const next = new Set(e)
      if (open) next.add(k)
      else next.delete(k)
      return next
    })
    if (open && conn && nodeId && children[k] === undefined) void load(conn, nodeId)
  }

  const selectRow = (row: Row) => {
    setSelectedKey(row.key)
    if (row.kind === 'node')
      selectRemote({
        connection: row.conn,
        nodeId: row.ref.node_id,
        nodeClass: row.ref.node_class,
        displayName: row.ref.display_name,
      })
  }

  const connectToggle = (p: Profile) => {
    const state = connections[p.id]?.state
    void run(() => (state === 'connected' || state === 'reconnecting' ? api.disconnect(p.id) : api.connect(p.id)))
  }

  const localServer = () =>
    run(async () => {
      const p = await api.localProfile()
      if (useStudio.getState().connections[p.id]?.state !== 'connected') await api.connect(p.id)
    })

  const profileMenu = (p: Profile): MenuEntry[] => {
    const connected = ['connected', 'reconnecting'].includes(connections[p.id]?.state ?? '')
    return [
      connected
        ? { label: t('client.disconnect'), icon: Unplug, onSelect: () => connectToggle(p) }
        : { label: t('client.connect'), icon: Plug, onSelect: () => connectToggle(p) },
      { label: t('client.edit'), icon: Pencil, onSelect: () => setDialog({ profile: p }) },
      'separator',
      { label: t('client.delete'), icon: Trash2, danger: true, shortcut: t('key.delete'), onSelect: () => setConfirm(p) },
    ]
  }

  const nodeMenu = (conn: string, ref: BrowseRef): MenuEntry[] => [
    {
      label: t('client.subscribe'),
      icon: Radio,
      disabled: ref.node_class !== 'Variable',
      onSelect: () => void run(() => subscribe(conn, ref)),
    },
    {
      label: t('client.readAttributes'),
      icon: Info,
      onSelect: () =>
        selectRemote({ connection: conn, nodeId: ref.node_id, nodeClass: ref.node_class, displayName: ref.display_name }),
    },
    { label: t('client.copyNodeId'), icon: Copy, onSelect: () => void navigator.clipboard?.writeText(ref.node_id) },
  ]

  const openMenu = (e: React.MouseEvent, row: Row) => {
    e.preventDefault()
    selectRow(row)
    if (row.kind === 'profile') setMenu({ x: e.clientX, y: e.clientY, items: profileMenu(row.profile) })
    else if (row.kind === 'node') setMenu({ x: e.clientX, y: e.clientY, items: nodeMenu(row.conn, row.ref) })
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    const navigable = rows.filter((r) => r.kind !== 'info')
    const at = navigable.findIndex((r) => r.key === selectedKey)
    const row = navigable[at]
    switch (e.key) {
      case 'ArrowDown':
        if (at < navigable.length - 1) selectRow(navigable[at + 1])
        break
      case 'ArrowUp':
        if (at > 0) selectRow(navigable[at - 1])
        break
      case 'ArrowRight':
        if (row?.kind === 'profile' && !expanded.has(row.key)) toggle(row.key)
        if (row?.kind === 'node' && row.ref.expandable && !expanded.has(row.key)) toggle(row.key, row.conn, row.ref.node_id)
        break
      case 'ArrowLeft':
        if (row && expanded.has(row.key)) toggle(row.key)
        break
      case 'Enter':
        if (row?.kind === 'node' && row.ref.node_class === 'Variable') void run(() => subscribe(row.conn, row.ref))
        if (row?.kind === 'profile') connectToggle(row.profile)
        break
      case 'Delete':
        if (row?.kind === 'profile') setConfirm(row.profile)
        break
      default:
        return
    }
    e.preventDefault()
  }

  return (
    <section className="panel" aria-label={t('client.connections')}>
      <SectionLabel
        right={
          <>
            <IconButton icon={Plus} label={t('client.add')} onClick={() => setDialog({})} />
            <IconButton icon={Zap} label={t('client.local')} onClick={() => void localServer()} />
          </>
        }
      >
        {t('client.connections')}
      </SectionLabel>
      {profiles.length === 0 ? (
        <EmptyState
          actions={
            <>
              <button type="button" className="btn btn-primary" onClick={() => setDialog({})}>
                <Plus {...ICON} aria-hidden />
                {t('client.add')}
              </button>
              <button type="button" className="btn" onClick={() => void localServer()}>
                <Zap {...ICON} aria-hidden />
                {t('client.local')}
              </button>
            </>
          }
        >
          {t('client.empty')}
        </EmptyState>
      ) : (
        <div ref={treeRef} className="tree" role="tree" tabIndex={0} aria-label={t('client.connections')} onKeyDown={onKeyDown}>
          {rows.map((row) => {
            if (row.kind === 'info')
              return (
                <div key={row.key} className={`tree-info${row.error ? ' error' : ''}`} style={{ paddingLeft: row.depth * 16 + 24 }}>
                  {row.text}
                </div>
              )
            const isSelected = row.key === selectedKey
            if (row.kind === 'profile') {
              const p = row.profile
              const conn = connections[p.id]
              const state = conn?.state ?? 'disconnected'
              const connected = state === 'connected' || state === 'reconnecting'
              return (
                <div
                  key={row.key}
                  role="treeitem"
                  aria-level={1}
                  aria-expanded={connected ? expanded.has(p.id) : undefined}
                  aria-selected={isSelected}
                  className={`tree-row profile-row${isSelected ? ' selected' : ''}`}
                  onClick={() => selectRow(row)}
                  onDoubleClick={() => connectToggle(p)}
                  onContextMenu={(e) => openMenu(e, row)}
                  title={conn?.error ?? p.endpoint_url}
                >
                  <button
                    type="button"
                    className="twisty"
                    tabIndex={-1}
                    aria-hidden
                    style={{ visibility: connected ? 'visible' : 'hidden' }}
                    onClick={(e) => {
                      e.stopPropagation()
                      toggle(p.id)
                    }}
                  >
                    {expanded.has(p.id) ? <ChevronDown {...ICON} /> : <ChevronRight {...ICON} />}
                  </button>
                  <span className={`dot state-${state}`} aria-label={t(`client.state.${state}`)} />
                  <Server {...ICON} className="node-icon" aria-hidden />
                  <span className="tree-label">{p.name}</span>
                  <span className="mono tree-meta">{p.endpoint_url.replace(/^opc\.tcp:\/\//, '')}</span>
                  <span className="row-actions">
                    <IconButton
                      icon={connected ? Unplug : Plug}
                      label={connected ? t('client.disconnect') : t('client.connect')}
                      onClick={() => connectToggle(p)}
                    />
                  </span>
                </div>
              )
            }
            const Icon = nodeIcon(row.ref.node_class)
            const isOpen = expanded.has(row.key)
            return (
              <div
                key={row.key}
                role="treeitem"
                aria-level={row.depth + 1}
                aria-expanded={row.ref.expandable ? isOpen : undefined}
                aria-selected={isSelected}
                className={`tree-row${isSelected || (remote?.connection === row.conn && remote.nodeId === row.ref.node_id) ? ' selected' : ''}`}
                style={{ paddingLeft: row.depth * 16 + 4 }}
                title={`${row.ref.node_id}\n${row.ref.browse_name}`}
                onClick={() => selectRow(row)}
                onDoubleClick={() => {
                  if (row.ref.node_class === 'Variable') void run(() => subscribe(row.conn, row.ref))
                  else if (row.ref.expandable) toggle(row.key, row.conn, row.ref.node_id)
                }}
                onContextMenu={(e) => openMenu(e, row)}
              >
                <button
                  type="button"
                  className="twisty"
                  tabIndex={-1}
                  aria-hidden
                  style={{ visibility: row.ref.expandable ? 'visible' : 'hidden' }}
                  onClick={(e) => {
                    e.stopPropagation()
                    toggle(row.key, row.conn, row.ref.node_id)
                  }}
                >
                  {isOpen ? <ChevronDown {...ICON} /> : <ChevronRight {...ICON} />}
                </button>
                <Icon {...ICON} className={`node-icon icon-${row.ref.node_class.toLowerCase()}`} aria-hidden />
                <span className="tree-label">{row.ref.display_name}</span>
                <DataTypeTag type={row.ref.data_type} />
              </div>
            )
          })}
        </div>
      )}
      <ErrorLine error={error} />
      {menu && <ContextMenu menu={menu} onClose={() => setMenu(null)} />}
      {dialog && <ConnectionDialog profile={dialog.profile} onClose={() => setDialog(null)} />}
      {confirm && (
        <Confirm
          message={t('client.confirmDelete', { name: confirm.name })}
          confirmLabel={t('client.delete')}
          danger
          onConfirm={() => void run(() => api.deleteProfile(confirm.id))}
          onClose={() => setConfirm(null)}
        />
      )}
    </section>
  )
}

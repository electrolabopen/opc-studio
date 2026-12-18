import { useEffect, useMemo, useRef, useState } from 'react'
import { ICON } from '../../icons'
import {
  Box,
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  Folder,
  FolderPlus,
  PackagePlus,
  Pencil,
  Plus,
  Radio,
  Tag,
  Trash2,
  Upload,
} from 'lucide-react'
import { api } from '../../api/client'
import type { AddressNode, AddressSpaceExport, NodeClass } from '../../api/types'
import { downloadText, fileTimestamp } from '../../format'
import { useT, type Key } from '../../i18n'
import { subscribeInClient } from '../../actions'
import { useStudio } from '../../store'
import { ROOT, childrenMap, newNode, splitNodeId, subtreeIds, visibleRows } from '../../tree'
import { ContextMenu, type MenuEntry, type MenuState } from '../ContextMenu'
import { Confirm } from '../Modal'
import { DataTypeTag, ErrorLine, FlashValue, IconButton, SectionLabel } from '../ui'

const CLASS_ICON = { Folder, Object: Box, Variable: Tag }

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

export function AddressTree() {
  const t = useT()
  const nodes = useStudio((s) => s.nodes)
  const values = useStudio((s) => s.values)
  const selected = useStudio((s) => s.selectedNode)
  const select = useStudio((s) => s.selectNode)
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set([ROOT]))
  const [renaming, setRenaming] = useState<{ id: string; fresh: boolean } | null>(null)
  const [menu, setMenu] = useState<MenuState | null>(null)
  const [confirm, setConfirm] = useState<{ text: string; label: string; run: () => void } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const treeRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const seen = useRef(new Set<string>())

  // Nodes that appear for the first time start expanded (the demo, an import).
  useEffect(() => {
    const fresh = nodes.filter((n) => !seen.current.has(n.id))
    if (fresh.length === 0) return
    fresh.forEach((n) => seen.current.add(n.id))
    setExpanded((e) => new Set([...e, ...fresh.map((n) => n.id)]))
  }, [nodes])

  const rows = useMemo(() => visibleRows(nodes, expanded), [nodes, expanded])
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes])
  const order = useMemo(() => [ROOT, ...rows.map((r) => r.node.id)], [rows])
  const current = selected ?? ROOT

  const run = async (op: () => Promise<unknown>) => {
    setError(null)
    try {
      await op()
    } catch (e) {
      setError(message(e))
    }
  }

  /** Where a new node goes: inside the selected folder/object, next to a variable. */
  const parentFor = (id: string): AddressNode | null => {
    const node = byId.get(id)
    if (!node) return null
    if (node.node_class === 'Variable') return node.parent_id ? (byId.get(node.parent_id) ?? null) : null
    return node
  }

  const add = (nodeClass: NodeClass, at = current) =>
    run(async () => {
      const parent = parentFor(at)
      const base: Key = nodeClass === 'Folder' ? 'tree.newFolder' : nodeClass === 'Object' ? 'tree.newObject' : 'tree.newVariable'
      const created = await api.createNode(newNode(nodes, parent, nodeClass, t(base)))
      setExpanded((e) => new Set([...e, parent?.id ?? ROOT, created.id]))
      select(created.id)
      setRenaming({ id: created.id, fresh: true })
    })

  const remove = (id: string) => {
    const node = byId.get(id)
    if (!node) return
    const count = subtreeIds(nodes, id).size
    setConfirm({
      text: t('tree.confirmDelete', { name: node.display_name || node.browse_name, n: count }),
      label: t('tree.delete'),
      run: () => run(() => api.deleteNode(id)),
    })
  }

  const rename = (id: string, name: string, fresh: boolean) => {
    setRenaming(null)
    const node = byId.get(id)
    const trimmed = name.trim()
    if (!node || !trimmed || trimmed === node.browse_name) return
    const update: AddressNode = { ...node, browse_name: trimmed }
    if (node.display_name === node.browse_name) update.display_name = ''
    // Right after "Add", the suggested NodeId follows the name.
    const id_ = splitNodeId(node.node_id)
    if (fresh && id_.kind === 's' && id_.ident.endsWith(node.browse_name)) {
      const ident = id_.ident.slice(0, id_.ident.length - node.browse_name.length) + trimmed
      if (!nodes.some((n) => n.node_id === `ns=${id_.ns};s=${ident}`))
        update.node_id = `ns=${id_.ns};s=${ident}`
    }
    void run(() => api.updateNode(id, update))
    treeRef.current?.focus()
  }

  const toggle = (id: string) =>
    setExpanded((e) => {
      const next = new Set(e)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  const selectId = (id: string) => select(id === ROOT ? null : id)

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (renaming) return
    const at = order.indexOf(current)
    const node = byId.get(current)
    const hasKids = current === ROOT || childrenMap(nodes).has(current)
    switch (e.key) {
      case 'ArrowDown':
        if (at < order.length - 1) selectId(order[at + 1])
        break
      case 'ArrowUp':
        if (at > 0) selectId(order[at - 1])
        break
      case 'ArrowRight':
        if (hasKids && !expanded.has(current)) toggle(current)
        else if (hasKids && at < order.length - 1) selectId(order[at + 1])
        break
      case 'ArrowLeft':
        if (hasKids && expanded.has(current)) toggle(current)
        else if (node) selectId(node.parent_id ?? ROOT)
        break
      case 'F2':
        if (node) setRenaming({ id: node.id, fresh: false })
        break
      case 'Delete':
        if (node) remove(node.id)
        break
      default:
        return
    }
    e.preventDefault()
  }

  const openMenu = (e: React.MouseEvent, id: string) => {
    e.preventDefault()
    selectId(id)
    const node = byId.get(id)
    const isVar = node?.node_class === 'Variable'
    const items: MenuEntry[] = [
      { label: t('tree.addFolder'), icon: FolderPlus, onSelect: () => void add('Folder', id), disabled: isVar },
      { label: t('tree.addObject'), icon: PackagePlus, onSelect: () => void add('Object', id), disabled: isVar },
      { label: t('tree.addVariable'), icon: Plus, onSelect: () => void add('Variable', id), disabled: isVar },
    ]
    if (node) {
      items.push(
        'separator',
        { label: t('tree.rename'), icon: Pencil, shortcut: 'F2', onSelect: () => setRenaming({ id, fresh: false }) },
        { label: t('tree.delete'), icon: Trash2, shortcut: t('key.delete'), danger: true, onSelect: () => remove(id) },
        'separator',
        {
          label: t('tree.copyNodeId'),
          icon: Copy,
          onSelect: () => void navigator.clipboard?.writeText(node.node_id),
        },
        {
          label: t('tree.subscribe'),
          icon: Radio,
          disabled: !isVar,
          onSelect: () => void run(() => subscribeInClient(node.node_id, node.display_name || node.browse_name)),
        },
      )
    }
    setMenu({ x: e.clientX, y: e.clientY, items })
  }

  const exportJson = () =>
    run(async () => {
      const data = await api.exportAddressSpace()
      downloadText(`address-space-${fileTimestamp()}.json`, JSON.stringify(data, null, 2) + '\n', 'application/json')
    })

  const importFile = async (file: File) => {
    setError(null)
    let data: AddressSpaceExport
    try {
      data = JSON.parse(await file.text()) as AddressSpaceExport
    } catch (e) {
      setError(message(e))
      return
    }
    setConfirm({
      text: t('tree.confirmImport', { n: nodes.length }),
      label: t('tree.import'),
      run: () => run(() => api.importAddressSpace(data)),
    })
  }

  const selectedNode = byId.get(current)
  return (
    <section className="panel" aria-label={t('tree.addressSpace')}>
      <SectionLabel
        right={
          <>
            <IconButton icon={FolderPlus} label={t('tree.addFolder')} onClick={() => void add('Folder')} />
            <IconButton icon={PackagePlus} label={t('tree.addObject')} onClick={() => void add('Object')} />
            <IconButton icon={Plus} label={t('tree.addVariable')} onClick={() => void add('Variable')} />
            <IconButton
              icon={Trash2}
              label={t('tree.delete')}
              shortcut={t('key.delete')}
              disabled={!selectedNode}
              onClick={() => selectedNode && remove(selectedNode.id)}
            />
            <span className="tool-sep" />
            <IconButton icon={Download} label={t('tree.export')} onClick={() => void exportJson()} />
            <IconButton icon={Upload} label={t('tree.import')} onClick={() => fileRef.current?.click()} />
            <input
              ref={fileRef}
              type="file"
              accept="application/json,.json"
              hidden
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) void importFile(file)
              }}
            />
          </>
        }
      >
        {t('tree.addressSpace')}
      </SectionLabel>
      <div
        ref={treeRef}
        className="tree"
        role="tree"
        tabIndex={0}
        aria-label={t('tree.addressSpace')}
        onKeyDown={onKeyDown}
      >
        <div
          role="treeitem"
          aria-level={1}
          aria-expanded={expanded.has(ROOT)}
          aria-selected={current === ROOT}
          className={`tree-row${current === ROOT ? ' selected' : ''}`}
          onClick={() => selectId(ROOT)}
          onContextMenu={(e) => openMenu(e, ROOT)}
        >
          <button type="button" className="twisty" tabIndex={-1} aria-hidden onClick={() => toggle(ROOT)}>
            {expanded.has(ROOT) ? <ChevronDown {...ICON} /> : <ChevronRight {...ICON} />}
          </button>
          <Folder {...ICON} className="node-icon" aria-hidden />
          <span className="tree-label">Objects</span>
          <span className="mono tree-meta">i=85</span>
        </div>
        {rows.map(({ node, depth, hasChildren }) => {
          const Icon = CLASS_ICON[node.node_class]
          const isSelected = node.id === current
          return (
            <div
              key={node.id}
              role="treeitem"
              aria-level={depth + 1}
              aria-expanded={hasChildren ? expanded.has(node.id) : undefined}
              aria-selected={isSelected}
              className={`tree-row${isSelected ? ' selected' : ''}`}
              style={{ paddingLeft: depth * 16 + 4 }}
              onClick={() => selectId(node.id)}
              onDoubleClick={() => setRenaming({ id: node.id, fresh: false })}
              onContextMenu={(e) => openMenu(e, node.id)}
            >
              <button
                type="button"
                className="twisty"
                tabIndex={-1}
                aria-hidden
                style={{ visibility: hasChildren ? 'visible' : 'hidden' }}
                onClick={(e) => {
                  e.stopPropagation()
                  toggle(node.id)
                }}
              >
                {expanded.has(node.id) ? <ChevronDown {...ICON} /> : <ChevronRight {...ICON} />}
              </button>
              <Icon {...ICON} className={`node-icon icon-${node.node_class.toLowerCase()}`} aria-hidden />
              {renaming?.id === node.id ? (
                <input
                  className="rename-input"
                  defaultValue={node.browse_name}
                  autoFocus
                  onFocus={(e) => e.currentTarget.select()}
                  onClick={(e) => e.stopPropagation()}
                  onBlur={(e) => rename(node.id, e.currentTarget.value, renaming.fresh)}
                  onKeyDown={(e) => {
                    e.stopPropagation()
                    if (e.key === 'Enter') e.currentTarget.blur()
                    if (e.key === 'Escape') {
                      setRenaming(null)
                      treeRef.current?.focus()
                    }
                  }}
                />
              ) : (
                <span className="tree-label">{node.display_name || node.browse_name}</span>
              )}
              {node.node_class === 'Variable' && (
                <>
                  <DataTypeTag type={node.data_type} />
                  {node.access === 'RW' && <span className="rw-tag mono" title="AccessLevel RW">RW</span>}
                  <FlashValue value={values[node.id]} className="tree-value" />
                </>
              )}
            </div>
          )
        })}
        {nodes.length === 0 && <p className="tree-empty">{t('tree.empty')}</p>}
      </div>
      <ErrorLine error={error} />
      {menu && <ContextMenu menu={menu} onClose={() => setMenu(null)} />}
      {confirm && (
        <Confirm
          message={confirm.text}
          confirmLabel={confirm.label}
          danger
          onConfirm={confirm.run}
          onClose={() => setConfirm(null)}
        />
      )}
    </section>
  )
}

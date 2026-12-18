import type { AddressNode, DataType, NodeClass } from './api/types'

export const ROOT = '__objects__'

/** Children of each node (``ROOT`` for the Objects folder), in list order. */
export function childrenMap(nodes: AddressNode[]): Map<string, AddressNode[]> {
  const map = new Map<string, AddressNode[]>()
  for (const node of nodes) {
    const parent = node.parent_id ?? ROOT
    const list = map.get(parent)
    if (list) list.push(node)
    else map.set(parent, [node])
  }
  return map
}

/** Ids of the node and all its descendants. */
export function subtreeIds(nodes: AddressNode[], id: string): Set<string> {
  const ids = new Set([id])
  for (const node of nodes) if (node.parent_id && ids.has(node.parent_id)) ids.add(node.id)
  return ids
}

/** Rows of the visible tree, depth first, skipping collapsed subtrees. */
export function visibleRows(
  nodes: AddressNode[],
  expanded: ReadonlySet<string>,
): { node: AddressNode; depth: number; hasChildren: boolean }[] {
  const children = childrenMap(nodes)
  const out: { node: AddressNode; depth: number; hasChildren: boolean }[] = []
  const walk = (parent: string, depth: number) => {
    for (const node of children.get(parent) ?? []) {
      const kids = children.has(node.id)
      out.push({ node, depth, hasChildren: kids })
      if (kids && expanded.has(node.id)) walk(node.id, depth + 1)
    }
  }
  if (expanded.has(ROOT)) walk(ROOT, 1)
  return out
}

const IDENT = /^ns=(\d+);([si])=(.*)$/s

export function splitNodeId(nodeId: string): { ns: number; kind: 's' | 'i'; ident: string } {
  const m = IDENT.exec(nodeId)
  if (!m) return { ns: 2, kind: 's', ident: nodeId }
  return { ns: Number(m[1]), kind: m[2] as 's' | 'i', ident: m[3] }
}

/** A BrowseName not yet used among the siblings: "Variable", "Variable2", ... */
export function freeName(siblings: AddressNode[], base: string): string {
  const used = new Set(siblings.map((n) => n.browse_name))
  if (!used.has(base)) return base
  for (let i = 2; ; i++) if (!used.has(`${base}${i}`)) return `${base}${i}`
}

/**
 * The NodeId suggested for a new node: the parent's string identifier plus the
 * BrowseName ("Planta.Bomba01.Caudal"), in the parent's namespace; unique.
 */
export function suggestNodeId(nodes: AddressNode[], parent: AddressNode | null, name: string): string {
  const used = new Set(nodes.map((n) => n.node_id))
  let ns = 2
  let prefix = ''
  if (parent) {
    const p = splitNodeId(parent.node_id)
    ns = p.ns
    prefix = p.kind === 's' ? `${p.ident}.` : `${parent.browse_name}.`
  }
  const base = `ns=${ns};s=${prefix}${name}`
  if (!used.has(base)) return base
  for (let i = 2; ; i++) if (!used.has(`${base}${i}`)) return `${base}${i}`
}

export function newNode(
  nodes: AddressNode[],
  parent: AddressNode | null,
  nodeClass: NodeClass,
  baseName: string,
): Partial<AddressNode> {
  const siblings = nodes.filter((n) => n.parent_id === (parent?.id ?? null))
  const name = freeName(siblings, baseName)
  const node: Partial<AddressNode> = {
    parent_id: parent?.id ?? null,
    node_class: nodeClass,
    node_id: suggestNodeId(nodes, parent, name),
    browse_name: name,
  }
  if (nodeClass === 'Variable') {
    const dataType: DataType = 'Double'
    Object.assign(node, { data_type: dataType, access: 'RW', source: 'static', value: 0 })
  }
  return node
}

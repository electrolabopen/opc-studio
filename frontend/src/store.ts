import { create } from 'zustand'
import { MAX_SERIES, appendSample, type Sample } from './chart'
import { numericValue } from './format'
import type { Lang } from './i18n'
import type {
  AddressNode,
  ClientWrite,
  ConnectionView,
  LogEntry,
  MonitoredItem,
  Profile,
  Scalar,
  ServerConfigView,
  ServerMessage,
  ServerStatus,
} from './api/types'

export type LinkState = 'connecting' | 'open' | 'closed' | 'unauthorized'
export type Tab = 'server' | 'client'

const MAX_WRITES = 500
const MAX_LOG = 500
const PREFS_KEY = 'opc-studio.prefs'
const PLOTTED_KEY = 'opc-studio.plotted'

export interface Prefs {
  theme: 'light' | 'dark'
  lang: Lang
  utc: boolean
}

function loadJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? { ...fallback, ...(JSON.parse(raw) as T) } : fallback
  } catch {
    return fallback
  }
}

function saveJson(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // storage blocked or full: the preference only lasts for this page
  }
}

function defaultPrefs(): Prefs {
  const lang: Lang = typeof navigator !== 'undefined' && navigator.language?.startsWith('en') ? 'en' : 'es'
  return { theme: 'light', lang, utc: false }
}

/**
 * Theme and language go on <html> as soon as they change, before any component's
 * effect runs: the chart reads the theme's colours from CSS variables when it is built.
 */
function applyPrefs(prefs: Prefs): Prefs {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = prefs.theme
    document.documentElement.lang = prefs.lang
  }
  return prefs
}

function loadPlotted(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(PLOTTED_KEY) ?? '[]')
    return Array.isArray(saved) ? saved.filter((v) => typeof v === 'string').slice(0, MAX_SERIES) : []
  } catch {
    return []
  }
}

/** The node selected in the client's remote tree. */
export interface RemoteSelection {
  connection: string
  nodeId: string
  nodeClass: string
  displayName: string
}

interface StudioState {
  link: LinkState
  tab: Tab
  setTab: (tab: Tab) => void
  prefs: Prefs
  setPrefs: (patch: Partial<Prefs>) => void

  server: ServerStatus | null
  config: ServerConfigView | null
  nodes: AddressNode[]
  values: Record<string, Scalar>
  writes: ClientWrite[]
  log: LogEntry[]
  selectedNode: string | null
  selectNode: (id: string | null) => void

  profiles: Profile[]
  connections: Record<string, ConnectionView>
  /** Monitored items in the order they were added. */
  items: MonitoredItem[]
  remote: RemoteSelection | null
  selectRemote: (sel: RemoteSelection | null) => void
  /** Items on the trend, in legend order. */
  plotted: string[]
  setPlotted: (ids: string[]) => void
  /** Samples per item id; buffers grow in place, the record is replaced on change. */
  history: Record<string, Sample[]>
  clearHistory: () => void

  setLink: (link: LinkState) => void
  handle: (message: ServerMessage) => void
}

function mergeItems(current: MonitoredItem[], updates: MonitoredItem[]): MonitoredItem[] {
  const byId = new Map(updates.map((u) => [u.id, u]))
  return current.map((item) => byId.get(item.id) ?? item)
}

export const useStudio = create<StudioState>((set, get) => ({
  link: 'connecting',
  tab: 'server',
  setTab: (tab) => set({ tab }),
  prefs: applyPrefs(loadJson<Prefs>(PREFS_KEY, defaultPrefs())),
  setPrefs: (patch) => {
    const prefs = { ...get().prefs, ...patch }
    saveJson(PREFS_KEY, prefs)
    set({ prefs: applyPrefs(prefs) })
  },

  server: null,
  config: null,
  nodes: [],
  values: {},
  writes: [],
  log: [],
  selectedNode: null,
  selectNode: (id) => set({ selectedNode: id }),

  profiles: [],
  connections: {},
  items: [],
  remote: null,
  selectRemote: (remote) => set({ remote }),
  plotted: loadPlotted(),
  setPlotted: (ids) => {
    const plotted = ids.slice(0, MAX_SERIES)
    saveJson(PLOTTED_KEY, plotted)
    set({ plotted })
  },
  history: {},
  clearHistory: () => set({ history: {} }),

  setLink: (link) => set({ link }),

  handle: (message) => {
    switch (message.type) {
      case 'snapshot': {
        const ids = new Set(message.items.map((i) => i.id))
        set({
          server: message.server,
          config: message.config,
          nodes: message.nodes,
          values: message.values,
          writes: [...message.writes].reverse(),
          log: [...message.log].reverse(),
          profiles: message.profiles,
          connections: Object.fromEntries(message.connections.map((c) => [c.id, c])),
          items: message.items,
          plotted: get().plotted.filter((id) => ids.has(id)),
        })
        break
      }
      case 'server':
        set({ server: message.data })
        break
      case 'nodes': {
        const ids = new Set(message.nodes.map((n) => n.id))
        const selected = get().selectedNode
        set({
          nodes: message.nodes,
          selectedNode: selected && !ids.has(selected) ? null : selected,
        })
        break
      }
      case 'values':
        set({ values: { ...get().values, ...message.values } })
        break
      case 'write':
        set({ writes: [message.data, ...get().writes].slice(0, MAX_WRITES) })
        break
      case 'log':
        set({ log: [message.data, ...get().log].slice(0, MAX_LOG) })
        break
      case 'profiles':
        set({ profiles: message.profiles })
        break
      case 'connection':
        set({ connections: { ...get().connections, [message.data.id]: message.data } })
        break
      case 'item_list': {
        const ids = new Set(message.items.map((i) => i.id))
        const history = { ...get().history }
        for (const id of Object.keys(history)) if (!ids.has(id)) delete history[id]
        set({
          items: message.items,
          plotted: get().plotted.filter((id) => ids.has(id)),
          history,
        })
        break
      }
      case 'items': {
        const history = get().history
        for (const item of message.items) {
          if (item.t === null) continue
          const buffer = history[item.id] ?? (history[item.id] = [])
          const v = item.status.severity === 'bad' ? null : numericValue(item.value)
          appendSample(buffer, { t: item.t, v })
        }
        set({ items: mergeItems(get().items, message.items), history: { ...history } })
        break
      }
    }
  },
}))

import type {
  AddressNode,
  AddressSpaceExport,
  AttributeRow,
  BrowseRef,
  ClientWrite,
  ConnectionView,
  Endpoint,
  MonitoredItem,
  Profile,
  ProfileInput,
  Scalar,
  ServerConfigInput,
  ServerConfigView,
  ServerStatus,
  Status,
} from './types'

export interface Health {
  status: string
  version: string
  auth: boolean
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

const TOKEN_KEY = 'opc-studio.token'

function readStoredToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

let token: string | null = readStoredToken()

export function getToken(): string | null {
  return token
}

/** Set the bearer token used when the server runs with OPC_STUDIO_TOKEN. */
export function setToken(value: string | null): void {
  token = value
  try {
    if (value) sessionStorage.setItem(TOKEN_KEY, value)
    else sessionStorage.removeItem(TOKEN_KEY)
  } catch {
    // storage unavailable: keep the token in memory only
  }
}

/** Turn FastAPI's error body (string or validation error list) into one message. */
export function errorMessage(body: unknown, fallback: string): string {
  if (!body || typeof body !== 'object' || !('detail' in body)) return fallback
  const detail = (body as { detail: unknown }).detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const field = (d.loc ?? []).filter((p) => p !== 'body').join('.')
        // Pydantic prefixes the messages of custom validators with "Value error, ".
        const msg = (d.msg ?? '').replace(/^Value error, /, '')
        return field ? `${field}: ${msg}` : msg
      })
      .join('; ')
  }
  return fallback
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  const res = await fetch(`/api${path}`, { ...init, headers })
  if (!res.ok) {
    let body: unknown = null
    try {
      body = await res.json()
    } catch {
      // not JSON
    }
    throw new ApiError(res.status, errorMessage(body, res.statusText))
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
})
const post = (): RequestInit => ({ method: 'POST' })
const enc = encodeURIComponent

export type ServerInfo = ServerStatus & { config: ServerConfigView }

export const getHealth = () => request<Health>('/health')

export const api = {
  // server
  getServer: () => request<ServerInfo>('/server'),
  saveServerConfig: (config: ServerConfigInput) =>
    request<ServerInfo>('/server/config', json('PUT', config)),
  startServer: () => request<ServerStatus>('/server/start', post()),
  stopServer: () => request<ServerStatus>('/server/stop', post()),
  restartServer: () => request<ServerStatus>('/server/restart', post()),
  createNode: (node: Partial<AddressNode>) =>
    request<AddressNode>('/server/nodes', json('POST', node)),
  updateNode: (id: string, node: AddressNode) =>
    request<AddressNode>(`/server/nodes/${enc(id)}`, json('PUT', node)),
  deleteNode: (id: string) => request<void>(`/server/nodes/${enc(id)}`, { method: 'DELETE' }),
  setValue: (id: string, value: Scalar) =>
    request<{ value: Scalar }>(`/server/nodes/${enc(id)}/value`, json('PUT', { value })),
  exportAddressSpace: () => request<AddressSpaceExport>('/server/address-space'),
  importAddressSpace: (data: AddressSpaceExport) =>
    request<{ nodes: number }>('/server/address-space', json('POST', data)),
  listWrites: () => request<ClientWrite[]>('/server/writes'),
  // client
  createProfile: (p: ProfileInput) => request<Profile>('/client/profiles', json('POST', p)),
  updateProfile: (id: string, p: ProfileInput) =>
    request<Profile>(`/client/profiles/${enc(id)}`, json('PUT', p)),
  deleteProfile: (id: string) =>
    request<void>(`/client/profiles/${enc(id)}`, { method: 'DELETE' }),
  localProfile: () => request<Profile>('/client/local-profile', post()),
  discover: (endpoint_url: string) =>
    request<Endpoint[]>('/client/discover', json('POST', { endpoint_url })),
  connect: (id: string) => request<ConnectionView>(`/client/connections/${enc(id)}/connect`, post()),
  disconnect: (id: string) =>
    request<ConnectionView>(`/client/connections/${enc(id)}/disconnect`, post()),
  browse: (id: string, nodeId: string) =>
    request<BrowseRef[]>(`/client/connections/${enc(id)}/browse?node_id=${enc(nodeId)}`),
  attributes: (id: string, nodeId: string) =>
    request<AttributeRow[]>(`/client/connections/${enc(id)}/attributes?node_id=${enc(nodeId)}`),
  write: (id: string, nodeId: string, value: unknown) =>
    request<{ status: Status }>(
      `/client/connections/${enc(id)}/write`,
      json('POST', { node_id: nodeId, value }),
    ),
  addItem: (item: {
    connection_id: string
    node_id: string
    display_name: string
    sampling_interval_ms: number
  }) => request<MonitoredItem>('/client/items', json('POST', item)),
  patchItem: (id: string, sampling_interval_ms: number) =>
    request<MonitoredItem>(`/client/items/${enc(id)}`, json('PATCH', { sampling_interval_ms })),
  deleteItem: (id: string) => request<void>(`/client/items/${enc(id)}`, { method: 'DELETE' }),
}

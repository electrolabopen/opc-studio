/** What the backend sends; mirrors the Python models and views. */

export type NodeClass = 'Folder' | 'Object' | 'Variable'
export type DataType =
  | 'Boolean'
  | 'Int16'
  | 'Int32'
  | 'UInt16'
  | 'UInt32'
  | 'Float'
  | 'Double'
  | 'String'
  | 'DateTime'
export type Access = 'R' | 'RW'
export type ValueSource = 'static' | 'simulated' | 'client'
export type SimKind = 'sine' | 'ramp' | 'random' | 'step' | 'counter' | 'toggle'

export const DATA_TYPES: DataType[] = [
  'Boolean',
  'Int16',
  'Int32',
  'UInt16',
  'UInt32',
  'Float',
  'Double',
  'String',
  'DateTime',
]

/** Simulations that make sense for each type (same rule as the backend). */
export const SIM_KINDS: Record<DataType, SimKind[]> = {
  Boolean: ['toggle', 'random', 'step'],
  Int16: ['sine', 'ramp', 'random', 'step', 'counter', 'toggle'],
  Int32: ['sine', 'ramp', 'random', 'step', 'counter', 'toggle'],
  UInt16: ['sine', 'ramp', 'random', 'step', 'counter', 'toggle'],
  UInt32: ['sine', 'ramp', 'random', 'step', 'counter', 'toggle'],
  Float: ['sine', 'ramp', 'random', 'step', 'counter', 'toggle'],
  Double: ['sine', 'ramp', 'random', 'step', 'counter', 'toggle'],
  String: [],
  DateTime: [],
}

export interface SimSpec {
  kind: SimKind
  interval_ms: number
  amplitude: number
  offset: number
  period_s: number
  min: number
  max: number
  step: number
}

export type Scalar = boolean | number | string | null

export interface AddressNode {
  id: string
  parent_id: string | null
  node_class: NodeClass
  node_id: string
  browse_name: string
  display_name: string
  description: string
  data_type: DataType | null
  access: Access
  unit: string
  source: ValueSource
  value: Scalar
  sim: SimSpec | null
}

export interface Status {
  code: number
  name: string
  doc: string
  severity: 'good' | 'uncertain' | 'bad'
}

export interface Session {
  session_id: string
  client: string
  user: string | null
  state: string
  connected_at: string
}

export interface ServerStatus {
  running: boolean
  endpoint: string
  started_at: string | null
  error: string | null
  sessions: Session[]
  restart_required: boolean
}

export interface ServerUserView {
  username: string
  has_password: boolean
}

export interface ServerConfigView {
  name: string
  host: string
  port: number
  namespaces: string[]
  allow_anonymous: boolean
  users: ServerUserView[]
  autostart: boolean
  endpoint: string
}

export interface ServerConfigInput {
  name: string
  host: string
  port: number
  namespaces: string[]
  allow_anonymous: boolean
  /** An empty password keeps the saved one. */
  users: { username: string; password: string }[]
}

export interface ClientWrite {
  time: string
  node_id: string
  node: string | null
  value: unknown
  status: Status
  user: string | null
}

export interface LogEntry {
  time: string
  source: 'server' | 'client'
  level: 'info' | 'warn' | 'error'
  message: string
}

export interface Profile {
  id: string
  name: string
  endpoint_url: string
  auth: 'anonymous' | 'username'
  username: string
  has_password: boolean
  timeout_s: number
}

export interface ProfileInput {
  id?: string
  name: string
  endpoint_url: string
  auth: 'anonymous' | 'username'
  username: string
  password: string
  timeout_s: number
}

export type ConnectionState = 'disconnected' | 'connecting' | 'connected' | 'reconnecting' | 'error'

export interface ConnectionView {
  id: string
  state: ConnectionState
  error: string | null
}

export interface Endpoint {
  endpoint_url: string
  security_mode: string
  security_policy: string
  security_level: number
  user_tokens: string[]
  server_name: string | null
  application_uri: string | null
  supported: boolean
}

export interface BrowseRef {
  node_id: string
  browse_name: string
  display_name: string
  node_class: string
  data_type: string | null
  expandable: boolean
}

export interface AttributeRow {
  attribute: string
  value: unknown
  status: Status
  source_timestamp?: string | null
  server_timestamp?: string | null
}

export interface MonitoredItem {
  id: string
  connection_id: string
  node_id: string
  display_name: string
  sampling_interval_ms: number
  data_type: string | null
  value: unknown
  status: Status
  source_timestamp: string | null
  server_timestamp: string | null
  /** Unix seconds of the last notification. */
  t: number | null
}

export interface AddressSpaceExport {
  format: string
  version: number
  namespaces: string[]
  nodes: AddressNode[]
}

export type ServerMessage =
  | {
      type: 'snapshot'
      server: ServerStatus
      config: ServerConfigView
      nodes: AddressNode[]
      values: Record<string, Scalar>
      writes: ClientWrite[]
      log: LogEntry[]
      profiles: Profile[]
      connections: ConnectionView[]
      items: MonitoredItem[]
    }
  | { type: 'server'; data: ServerStatus }
  | { type: 'nodes'; nodes: AddressNode[] }
  | { type: 'values'; values: Record<string, Scalar> }
  | { type: 'write'; data: ClientWrite }
  | { type: 'log'; data: LogEntry }
  | { type: 'profiles'; profiles: Profile[] }
  | { type: 'connection'; data: ConnectionView }
  | { type: 'item_list'; items: MonitoredItem[] }
  | { type: 'items'; items: MonitoredItem[] }

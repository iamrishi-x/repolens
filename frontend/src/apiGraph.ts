// V3 client: Neo4j knowledge graph and Migration Studio. Credentials never come back from these endpoints.
import { enc, request, send } from './api'

export interface NeoNode { _kind: 'node'; id: string; labels: string[]; properties: Record<string, unknown> }
export interface NeoRel { _kind: 'relationship'; id: string; type: string; start: string; end: string; properties: Record<string, unknown> }
export interface NeoGraph { nodes: NeoNode[]; relationships: NeoRel[] }
export interface NeoResult {
  columns: string[]; rows: Record<string, unknown>[]; graph: NeoGraph
  count: number; truncated: boolean; limit: number; duration_ms: number; template?: string; title?: string; cypher?: string
}
export interface NeoStatus {
  configured: boolean; uri: string; username: string | null; auth_mode: string; database: string; allow_writes: boolean
  password_configured: boolean; connected: boolean; version: string | null; edition: string | null; latency_ms?: number
  active_database?: string | null; databases: { name: string; currentStatus: string; default: boolean; statusMessage?: string }[]
  diagnostics: string[]; error?: { code: string; message: string }
}
export interface NeoSchema {
  labels: { label: string; count: number }[]; relationship_types: { type: string; count: number }[]; property_keys: string[]
  constraints: Record<string, unknown>[]; indexes: Record<string, unknown>[]; totals: { nodes: number; relationships: number }
}
export interface NeoCompat {
  registry_version: string; totals: { nodes: number; relationships: number }
  labels: { label: string; count: number; concept: string | null; status: string; properties: string[]; identity_key: string | null
    missing: string[]; duplicate_candidates: { key: string; count: number }[] }[]
  relationship_types: { type: string; count: number; concept: string | null; status: string; note: string | null
    observed_patterns: { from_labels: string[]; to_labels: string[]; c: number }[] }[]
  summary: { mapped_labels: number; unknown_labels: string[]; mapped_relationships: number; labels_with_duplicates: string[]; repolens_nodes: number }
}
export interface SyncPlan {
  token: string; project: string; snapshot: string; target: { uri: string; database: string }; writes_enabled: boolean
  existing_schema: Record<string, unknown>
  scope: { nodes: number; relationships: number; by_label: Record<string, number>; by_type: Record<string, number> }
  schema_changes: string[]; existing_repolens_nodes: { this_project: number; other_projects: { project: string; c: number }[] }
  conflicts: { kind: string; detail: unknown; resolution: string }[]; label_map: Record<string, string>
  previous_sync: Record<string, unknown> | null
}
export interface SyncProgress { status: string; percent?: number; stage?: string; error?: string; report?: Record<string, unknown>; last?: Record<string, unknown> | null }
export interface MigrationSummary {
  id: string; name: string; legacy_project: string; target_project: string; source_tech: string; target_tech: string
  created_at: string; summary: Record<string, number>
}
export interface MappingRow {
  legacy: string; target: string | null; kind: string; status: string; method: string | null; score: number; reasons: string[]; notes: string
  evidence: string[]; history: { at: string; action: string; from: string; to: string; note: string }[]
  legacy_entity: Record<string, unknown> | null; target_entity: Record<string, unknown> | null
}
export interface MigrationDetail {
  migration: { id: string; name: string; legacy_name: string; target_name: string; source_tech: string; target_tech: string; analyzed_at: string }
  coverage: { totals: Record<string, number>; by_kind: Record<string, Record<string, number>> }
  mappings: MappingRow[]; target_only: Record<string, unknown>[]; unresolved_dependencies: { module: string; depends_on: string }[]
  target_choices: { key: string; kind: string; name: string }[]
}
export interface ParityFinding {
  legacy: Record<string, unknown> | null; target: Record<string, unknown> | null; category: string
  checks: { aspect: string; legacy: unknown; target: unknown; result: string }[]; evidence: string[]; note?: string
}
export interface GraphAnswer { answer: string; template: string; template_title?: string; references: string[]; graph: NeoGraph; cypher?: string }

export const neo = {
  status: () => request<NeoStatus>('/api/neo4j/status'),
  config: (body: Record<string, unknown>) => request<NeoStatus>('/api/neo4j/config', send('PUT', body)),
  reconnect: () => request<NeoStatus>('/api/neo4j/reconnect', send('POST')),
  schema: () => request<NeoSchema>('/api/neo4j/schema'),
  compat: () => request<NeoCompat>('/api/neo4j/compatibility'),
  search: (q: string, label: string, project: string, limit: number) =>
    request<NeoResult>(`/api/neo4j/search?q=${enc(q)}&label=${enc(label)}&project=${enc(project)}&limit=${limit}`),
  expand: (id: string, depth: number, direction: string, relType: string, limit: number) =>
    request<NeoResult>(`/api/neo4j/expand?id=${enc(id)}&depth=${depth}&direction=${direction}&rel_type=${enc(relType)}&limit=${limit}`),
  node: (id: string) =>
    request<{ node: NeoNode; outgoing: { type: string; count: number }[]; incoming: { type: string; count: number }[] }>(`/api/neo4j/node?id=${enc(id)}`),
  query: (cypher: string, limit: number, timeout: number) => request<NeoResult>('/api/neo4j/query', send('POST', { cypher, limit, timeout })),
  history: () => request<{ at: string; cypher: string; ok: boolean; count?: number; duration_ms?: number; error?: string }[]>('/api/neo4j/history'),
  saved: () => request<{ name: string; cypher: string }[]>('/api/neo4j/saved-queries'),
  save: (name: string, cypher: string) => request<{ name: string; cypher: string }[]>('/api/neo4j/saved-queries', send('POST', { name, cypher })),
  unsave: (name: string) => request<{ name: string; cypher: string }[]>(`/api/neo4j/saved-queries/${enc(name)}`, send('DELETE')),
  templates: () => request<{ key: string; title: string; params: string[] }[]>('/api/neo4j/templates'),
  template: (key: string, project: string, params: Record<string, unknown>, limit = 150) =>
    request<NeoResult>(`/api/neo4j/templates/${key}`, send('POST', { project, params, limit })),
  plan: (pid: string) => request<SyncPlan>(`/api/projects/${pid}/graph-sync/plan`),
  sync: (pid: string, token: string) => request<SyncProgress>(`/api/projects/${pid}/graph-sync`, send('POST', { token })),
  syncProgress: (pid: string) => request<SyncProgress>(`/api/projects/${pid}/graph-sync/progress`),
  ask: (pid: string, question: string) => request<GraphAnswer>(`/api/projects/${pid}/graph-ask`, send('POST', { question })),
}

export const mig = {
  list: () => request<MigrationSummary[]>('/api/migrations'),
  meta: () => request<{ statuses: string[]; parity: string[]; reports: Record<string, string> }>('/api/migrations-meta'),
  create: (body: Record<string, string>) => request<{ id: string }>('/api/migrations', send('POST', body)),
  get: (id: string) => request<MigrationDetail>(`/api/migrations/${id}`),
  remove: (id: string) => request<unknown>(`/api/migrations/${id}`, send('DELETE')),
  analyze: (id: string) => request<MigrationDetail>(`/api/migrations/${id}/analyze`, send('POST')),
  act: (id: string, body: Record<string, unknown>) => request<MigrationDetail>(`/api/migrations/${id}/mappings`, send('POST', body)),
  parity: (id: string) => request<{ summary: Record<string, number>; findings: ParityFinding[] }>(`/api/migrations/${id}/parity`),
  reportUrl: (id: string, kind: string, format: 'md' | 'csv') => `/api/migrations/${id}/reports/${kind}?format=${format}`,
}

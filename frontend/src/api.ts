export type Confidence = 'confirmed' | 'inferred' | 'unknown'
export interface Role { role: string; confidence: Confidence; evidence: string }
export interface SymbolRec { name: string; kind: string; line: number; end_line?: number }
export interface Endpoint {
  id: string; method: string; path: string; line: number; evidence: string; file: string; module: string
  handler?: string; handler_method?: string; auth?: string; request?: string; response?: string
}
export interface FileRec {
  path: string; size: number; lines: number; language: string | null; roles: Role[]
  endpoints?: Endpoint[]; db?: string[]; imports?: string[]; http_calls?: string[]; sensitive?: boolean
  symbols?: SymbolRec[]; symbol_method?: string; skipped?: string
}
export interface Module {
  id: string; path: string; name: string; files: number; code_files: number; lines: number; symbols: number; test_files: number
  languages: string[]; roles: Record<string, number>; kind: string; kind_confidence: Confidence; kind_evidence: string
  endpoints: number; databases: string[]; key_files: string[]
}
export interface Relationship {
  from: string; to: string; type: 'imports' | 'http' | 'database'; count: number; confidence: Confidence; evidence: string[]; label?: string
}
export interface Entity {
  id: string; type: string; name: string; path: string | null; module: string | null; confidence: Confidence; evidence: string[]
  line_start?: number; line_end?: number | null; kind?: string; language?: string
}
export interface GraphRel {
  id: string; source: string; target: string; type: string; confidence: Confidence; evidence: string[]; count?: number; method?: string
}
export interface Package {
  path: string; ecosystem: string; kind: string; name: string | null; manifests: string[]
  dependencies: string[]; dev_dependencies: string[]; scripts: Record<string, string>
}
export interface Insights {
  fan_in: { path: string; count: number }[]; fan_out: { path: string; count: number }[]
  largest_files: { path: string; lines: number }[]; file_cycles: string[][]; module_cycles: string[][]
  orphan_candidates: string[] | null; orphan_note: string
  test_ratio: { module: string; code_files: number; test_files: number }[]; skipped_files: { path: string; reason: string }[]
}
export interface Analysis {
  schema_version: string; root_path: string; name: string; status: string; warnings: string[]; analyzed_at: string; analysis_id: string
  stats: {
    files: number; directories: number; lines: number; code_files: number; code_lines: number; size_bytes: number
    skipped_dirs: Record<string, number>; skipped_files: Record<string, number>; truncated: boolean
    endpoints: number; modules: number; relationships: number; symbols: number
  }
  languages: { name: string; files: number; lines: number; percent: number }[]
  frameworks: { name: string; category: string; evidence: string; package: string }[]
  packages: Package[]
  project_types: string[]
  config_files: { path: string; description: string }[]
  files: FileRec[]
  analysis: {
    modules: Module[]; components: (Role & { path: string; module: string })[]; endpoints: Endpoint[]
    databases: { tech: string; files: string[]; modules: string[] }[]; relationships: Relationship[]
    entrypoints: (Role & { path: string })[]; file_imports: { from: string; to: string; confidence: Confidence }[]
    calls: { from: string; to: string; line: number }[]
    graph: { entities: Entity[]; relationships: GraphRel[] }; insights: Insights
    diagrams: { architecture: string; layers?: string }; notes: string[]
  }
}
export interface ProjectMeta {
  id: string; name: string; root_path: string; added_at: string; analysis_status: string; analyzed_at: string | null
  analysis_id?: string; analysis_message: string | null; has_docs?: boolean
  summary?: { files: number; code_files: number; code_lines: number; modules: number; endpoints: number; relationships: number
    symbols: number; languages: number; frameworks: string[] }
  activity?: { at: string; kind: string; message: string }[]
}
export interface Progress { status: string; stage: string; percent: number; message: string; error: string | null }
export interface AIStatus {
  provider: string; label: string; model: string; mock: boolean; requested: string; fable_model: string; fable_base_url: string
  fable_effort: string; fable_timeout_seconds: number; key_configured: boolean; key_source: string | null
}
export interface Health { status: string; version: string; ai: AIStatus }
export interface DocListing {
  meta: { provider: string; model: string; label: string; generated_at: string; missing_sections: string[]; warning: string | null
    edited: Record<string, string>; stale: boolean; sent_to_provider: boolean } | null
  documents: { name: string; title: string; exists: boolean; edited_at: string | null }[]
  output_dir: string
}
export interface ChatReply {
  answer: string; provider: string; model: string; sent_to_provider: boolean; context_chars: number
  sources: { path: string; start: number; end: number; symbol: string | null; why: string[] }[]
}
export interface FlowNode { id: string; label: string; type: string; path: string | null; line: number | null; confidence: Confidence; detail: string | null }
export interface Flow { endpoint: Endpoint; nodes: FlowNode[]; edges: { source: string; target: string; type: string; confidence: Confidence; evidence: string }[]; label: string }
export interface ImpactResult {
  target: { type: string; id: string; label: string; files: string[] }
  direct: { path: string; depth: number; via: string }[]; indirect: { path: string; depth: number; via: string }[]
  callers: { from: string; line: number }[]; endpoints: Endpoint[]; tests: string[]; modules: string[]; docs: string[]; label: string
}
export interface GeneralSettings {
  extra_ignored_dirs: string[]; max_file_kb: number; max_files: number; builtin_ignored_dirs: string[]; data_dir: string; output_dir: string
}

export class ApiError extends Error {
  constructor(message: string, public code: string, public status: number) { super(message) }
}

export async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, init)
  } catch {
    throw new ApiError('Cannot reach the RepoLens backend. Is it running on port 8000?', 'offline', 0)
  }
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`, code = 'http_error'
    try {
      const body = await res.json()
      if (body.error) { message = body.error.message; code = body.error.code }
    } catch {
      if (res.status >= 500) message = `Backend error or backend not running (HTTP ${res.status}).`
    }
    throw new ApiError(message, code, res.status)
  }
  return res.json()
}

export const send = (method: string, body?: unknown): RequestInit => ({
  method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body),
})
const P = (id: string) => `/api/projects/${id}`
export const enc = encodeURIComponent

export const api = {
  health: () => request<Health>('/api/health'),
  pickFolder: () => request<{ path: string | null }>('/api/system/pick-folder', send('POST')),
  projects: () => request<ProjectMeta[]>('/api/projects'),
  project: (id: string) => request<ProjectMeta>(P(id)),
  addProject: (path: string) => request<ProjectMeta>('/api/projects', send('POST', { path, analyze: true })),
  removeProject: (id: string) => request<unknown>(P(id), send('DELETE')),
  analyze: (id: string) => request<Progress>(`${P(id)}/analyze`, send('POST')),
  progress: (id: string) => request<Progress>(`${P(id)}/progress`),
  analysis: (id: string) => request<Analysis>(`${P(id)}/analysis`),
  search: (id: string, q: string) => request<{ files: string[]; symbols: (SymbolRec & { path: string })[]; endpoints: { id: string; label: string; file: string }[] }>(`${P(id)}/search?q=${enc(q)}`),
  flow: (id: string, endpointId: string) => request<Flow>(`${P(id)}/execution-flow?endpoint_id=${enc(endpointId)}`),
  impact: (id: string, target_type: string, target: string) => request<ImpactResult>(`${P(id)}/impact-analysis`, send('POST', { target_type, target })),
  docs: (id: string) => request<DocListing>(`${P(id)}/documentation`),
  generateDocs: (id: string, provider: string) => request<DocListing>(`${P(id)}/documentation/generate`, send('POST', { provider })),
  doc: (id: string, name: string) => request<{ name: string; content: string }>(`${P(id)}/documentation/${name}`),
  saveDoc: (id: string, name: string, content: string) => request<unknown>(`${P(id)}/documentation/${name}`, send('PUT', { content })),
  regenerateDoc: (id: string, name: string, provider: string) =>
    request<{ content: string }>(`${P(id)}/documentation/${name}/regenerate`, send('POST', { provider })),
  exportUrl: (id: string, names?: string[]) => `${P(id)}/documentation/export${names?.length ? `?docs_param=${enc(names.join(','))}` : ''}`,
  chat: (id: string, question: string, history: { role: string; content: string }[]) =>
    request<ChatReply>(`${P(id)}/chat`, send('POST', { question, history })),
  aiSettings: () => request<AIStatus>('/api/settings/ai-provider'),
  saveAiSettings: (body: Record<string, unknown>) => request<AIStatus>('/api/settings/ai-provider', send('PUT', body)),
  testAi: () => request<{ provider: string; ok: boolean; status: string; model: string; display_name: string }>('/api/settings/ai-provider/test', send('POST')),
  general: () => request<GeneralSettings>('/api/settings/general'),
  saveGeneral: (body: Partial<GeneralSettings>) => request<GeneralSettings>('/api/settings/general', send('PUT', body)),
}

export function formatBytes(n: number): string {
  const units = ['B', 'KB', 'MB', 'GB']
  let i = 0
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++ }
  return `${n.toFixed(i ? 1 : 0)} ${units[i]}`
}

export const timeAgo = (iso: string | null | undefined) => {
  if (!iso) return 'never'
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return new Date(iso).toLocaleDateString()
}

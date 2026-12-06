export type Confidence = 'confirmed' | 'inferred'
export interface Role { role: string; confidence: Confidence; evidence: string }
export interface Endpoint { method: string; path: string; line: number; evidence: string; file: string; module: string }
export interface FileRec {
  path: string; size: number; lines: number; language: string | null; roles: Role[]
  endpoints?: Endpoint[]; db?: string[]; imports?: string[]; http_calls?: string[]; sensitive?: boolean
}
export interface Module {
  id: string; path: string; name: string; files: number; code_files: number; lines: number; languages: string[]
  roles: Record<string, number>; kind: string; kind_confidence: Confidence; kind_evidence: string
  endpoints: number; databases: string[]; key_files: string[]
}
export interface Relationship {
  from: string; to: string; type: 'imports' | 'http' | 'database'; count: number; confidence: Confidence; evidence: string[]; label?: string
}
export interface Package {
  path: string; ecosystem: string; kind: string; name: string | null; manifests: string[]
  dependencies: string[]; dev_dependencies: string[]; scripts: Record<string, string>
}
export interface Docs {
  provider: string; model: string; label: string; warning: string | null; missing_sections: string[]
  generated_at: string; stale: boolean; sections: Record<string, string>; files: Record<string, string>
}
export interface Project {
  id: string; name: string; path: string; scanned_at: string
  stats: { files: number; directories: number; lines: number; code_files: number; code_lines: number; size_bytes: number
    skipped_dirs: Record<string, number>; truncated: boolean; endpoints: number; modules: number }
  languages: { name: string; files: number; lines: number; percent: number }[]
  frameworks: { name: string; category: string; evidence: string; package: string }[]
  packages: Package[]
  project_types: string[]
  config_files: { path: string; description: string }[]
  files: FileRec[]
  analysis: {
    modules: Module[]; components: (Role & { path: string; module: string })[]; endpoints: Endpoint[]
    databases: { tech: string; files: string[]; modules: string[] }[]; relationships: Relationship[]
    diagrams: { architecture: string; layers?: string }; notes: string[]
  }
  docs: Docs | null
}
export interface ProjectSummary { id: string; name: string; path: string; scanned_at: string; has_docs: boolean }
export interface Health { provider: string; model: string; fable_configured: boolean }
export interface BrowseResult { path: string; parent: string | null; dirs: string[]; drives: string[] }

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, init)
  } catch {
    throw new Error('Cannot reach the RepoLens backend. Is it running on port 8000?')
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (body.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      if (res.status >= 500) detail = `Backend error or backend not running (HTTP ${res.status}).`
    }
    throw new Error(detail)
  }
  return res.json()
}

const json = (body: unknown): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
})

export const api = {
  health: () => request<Health>('/api/health'),
  browse: (path: string) => request<BrowseResult>(`/api/browse?path=${encodeURIComponent(path)}`),
  scan: (path: string) => request<Project>('/api/scan', json({ path })),
  projects: () => request<ProjectSummary[]>('/api/projects'),
  project: (id: string) => request<Project>(`/api/projects/${id}`),
  remove: (id: string) => request<unknown>(`/api/projects/${id}`, { method: 'DELETE' }),
  generate: (id: string, provider: string) => request<Docs>(`/api/projects/${id}/generate`, json({ provider })),
  exportUrl: (id: string) => `/api/projects/${id}/export`,
}

export function formatBytes(n: number): string {
  const units = ['B', 'KB', 'MB', 'GB']
  let i = 0
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++ }
  return `${n.toFixed(i ? 1 : 0)} ${units[i]}`
}

import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, ChevronLeft, ChevronRight, FolderPlus, Loader2, Play } from 'lucide-react'
import { compareValues, pageWindow } from '../lib/table'
import { useApp } from '../state'

const LANG_COLORS: Record<string, string> = {
  Python: '#3572A5', TypeScript: '#3178c6', JavaScript: '#f1e05a', Go: '#00ADD8', 'C#': '#178600', Java: '#b07219',
  Kotlin: '#A97BFF', Rust: '#dea584', Ruby: '#c0392b', PHP: '#7a86b8', HTML: '#e34c26', CSS: '#8e5cd9', SCSS: '#c6538c',
  Shell: '#89e051', PowerShell: '#5391FE', Vue: '#41b883', Svelte: '#ff3e00', SQL: '#e38c00', C: '#a8b9cc', 'C++': '#f34b7d',
  Swift: '#F05138', Dart: '#00B4AB', Docker: '#4f8fb0', Razor: '#8f6cf0', Scala: '#c22d40', LESS: '#4a78b5',
}
export const langColor = (lang: string | null) => (lang && LANG_COLORS[lang]) || '#64748b'

export function Badge({ value, title }: { value: string; title?: string }) {
  return <span className={`badge ${value}`} title={title}>{value}</span>
}

export function StatusBadge({ status }: { status: string }) {
  const label: Record<string, string> = { completed: 'Analyzed', partial: 'Partial', running: 'Analyzing', failed: 'Failed', not_started: 'Not analyzed' }
  return <span className={`status ${status}`}>{status === 'running' && <Loader2 size={12} className="spin" />}{label[status] ?? status}</span>
}

export function Method({ m }: { m: string }) {
  return <span className={`method ${m}`}>{m}</span>
}

export function Stat({ label, value, sub, icon }: { label: string; value: string | number; sub?: string; icon?: ReactNode }) {
  return (
    <div className="stat">
      <div className="stat-top">{icon}<span className="stat-label">{label}</span></div>
      <div className="stat-value">{typeof value === 'number' ? value.toLocaleString() : value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
      </div>
      {actions && <div className="row wrap">{actions}</div>}
    </div>
  )
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty-state">
      <h3>{title}</h3>
      {children && <div className="muted">{children}</div>}
      {action && <div className="row center">{action}</div>}
    </div>
  )
}

export function ProgressBar({ percent, label }: { percent: number; label?: string }) {
  return (
    <div className="progress" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label={label ?? 'Progress'}>
      <div style={{ width: `${Math.max(2, percent)}%` }} />
    </div>
  )
}

/** Renders children only when the active project has a loaded analysis; otherwise explains what to do. */
export function RequireAnalysis({ children }: { children: ReactNode }) {
  const { projects, projectsLoaded, active, analysis, analysisError, progress, startAnalysis } = useApp()
  if (!projectsLoaded) return <p className="muted"><Loader2 size={14} className="spin" /> Loading…</p>
  if (!projects.length || !active) {
    return (
      <Empty title="No repository yet" action={<Link className="button primary" to="/projects/new"><FolderPlus size={16} /> Add repository</Link>}>
        Add a local repository to start. RepoLens only reads files; it never runs repository code.
      </Empty>
    )
  }
  if (active.analysis_status === 'running') {
    return (
      <div className="panel">
        <h3><Loader2 size={16} className="spin" /> Analyzing {active.name}…</h3>
        <ProgressBar percent={progress?.percent ?? 0} label="Analysis progress" />
        <p className="muted small">{progress?.stage} {progress?.message && `— ${progress.message}`}</p>
      </div>
    )
  }
  if (active.analysis_status === 'failed' && !active.analysis_id) {
    return (
      <Empty title="Analysis failed" action={<button className="primary" onClick={() => startAnalysis()}><Play size={16} /> Try again</button>}>
        <span className="error-text"><AlertTriangle size={14} /> {active.analysis_message}</span>
      </Empty>
    )
  }
  if (!active.analysis_id) {
    return (
      <Empty title={`${active.name} has not been analyzed`} action={<button className="primary" onClick={() => startAnalysis()}><Play size={16} /> Analyze now</button>}>
        Analysis scans files locally; no AI key is needed.
      </Empty>
    )
  }
  if (analysisError) return <div className="alert error">{analysisError}</div>
  if (!analysis) return <p className="muted"><Loader2 size={14} className="spin" /> Loading analysis…</p>
  return <>{children}</>
}

/** Client-side paging; jumps back to page 1 when the (filtered) list changes size. */
export function usePaged<T>(items: T[], size = 50) {
  const [page, setPage] = useState(0)
  useEffect(() => setPage(0), [items.length])
  const w = pageWindow(items.length, page, size)
  return { rows: items.slice(w.start, w.end), page: w.current, pages: w.pages, total: items.length, size, setPage }
}

export function Pager({ p }: { p: { page: number; pages: number; total: number; size: number; setPage: (n: number) => void } }) {
  if (p.pages <= 1) return null
  const from = p.page * p.size + 1, to = Math.min(p.total, (p.page + 1) * p.size)
  return (
    <div className="pager small" role="navigation" aria-label="Pagination">
      <span className="muted">{from}–{to} of {p.total.toLocaleString()}</span>
      <button className="sm" onClick={() => p.setPage(p.page - 1)} disabled={p.page === 0} aria-label="Previous page"><ChevronLeft size={14} /></button>
      <span>Page {p.page + 1} / {p.pages}</span>
      <button className="sm" onClick={() => p.setPage(p.page + 1)} disabled={p.page >= p.pages - 1} aria-label="Next page"><ChevronRight size={14} /></button>
    </div>
  )
}

export interface SortState<K extends string> { key: K; dir: 1 | -1 }

/** Sorts by the chosen column; clicking the same column flips direction. Numbers sort numerically. */
export function useSort<T, K extends string>(items: T[], initial: K, get: (item: T, key: K) => string | number | null | undefined) {
  const [sort, setSort] = useState<SortState<K>>({ key: initial, dir: 1 })
  const sorted = useMemo(() => [...items].sort((a, b) => compareValues(get(a, sort.key), get(b, sort.key)) * sort.dir), [items, sort])
  const toggle = (key: K) => setSort((s) => (s.key === key ? { key, dir: s.dir === 1 ? -1 : 1 } : { key, dir: 1 }))
  return { sorted, sort, toggle }
}

export function SortHeader<K extends string>({ label, k, sort, toggle }: { label: string; k: K; sort: SortState<K>; toggle: (k: K) => void }) {
  const on = sort.key === k
  return (
    <th aria-sort={on ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'}>
      <button className="link sort" onClick={(e) => { e.stopPropagation(); toggle(k) }}>{label}{on ? (sort.dir === 1 ? ' ▲' : ' ▼') : ''}</button>
    </th>
  )
}

export function download(name: string, content: string | Blob, type = 'text/markdown') {
  const url = URL.createObjectURL(content instanceof Blob ? content : new Blob([content], { type }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name.split('/').pop() })
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

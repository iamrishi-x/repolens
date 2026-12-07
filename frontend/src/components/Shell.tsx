import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity, BookOpen, Boxes, Cpu, FileCode2, FileText, FolderGit2, FolderPlus, FolderTree, GitBranch, Lightbulb,
  Database, GitCompare, LayoutDashboard, Menu, Table2, Terminal, UploadCloud, MessageSquare, Moon, Network, Route, Search, Settings, Share2, SlidersHorizontal, Sun, Target, Waypoints,
} from 'lucide-react'
import { api } from '../api'
import { useApp } from '../state'
import { StatusBadge } from './ui'

const NAV: { group: string; items: [string, string, typeof LayoutDashboard][] }[] = [
  { group: 'Workspace', items: [['/', 'Dashboard', LayoutDashboard], ['/projects', 'Projects', FolderGit2], ['/projects/new', 'Add Repository', FolderPlus]] },
  { group: 'Understand', items: [['/architecture', 'Architecture', Network], ['/modules', 'Modules', Boxes], ['/dependencies', 'Dependencies', Share2],
    ['/api-explorer', 'API Explorer', Route], ['/flows', 'Execution Flows', Waypoints], ['/files', 'Repository Files', FolderTree]] },
  { group: 'Documentation', items: [['/docs', 'Overview', BookOpen], ['/docs/README.md', 'README', FileText], ['/docs/INSTALLATION.md', 'Installation Guide', FileText],
    ['/docs/ARCHITECTURE.md', 'Architecture Guide', FileText], ['/docs/API_REFERENCE.md', 'API Reference', FileText], ['/docs/MODULES.md', 'Module Documentation', FileText]] },
  { group: 'Intelligence', items: [['/ask', 'Ask Your Code', MessageSquare], ['/impact', 'Impact Analysis', Target], ['/insights', 'Code Insights', Lightbulb]] },
  { group: 'Knowledge Graph', items: [['/knowledge-graph', 'Graph Sync & Views', UploadCloud], ['/neo4j/browser', 'Graph Browser', Network],
    ['/neo4j/cypher', 'Cypher Workspace', Terminal], ['/neo4j/schema', 'Schema Explorer', Table2], ['/neo4j', 'Neo4j Connection', Database]] },
  { group: 'Migration', items: [['/migration', 'Migration Studio', GitCompare]] },
  { group: 'Settings', items: [['/settings/ai', 'AI Provider', Cpu], ['/settings/general', 'General Settings', SlidersHorizontal]] },
]

function GlobalSearch() {
  const { activeId, analysis } = useApp()
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [res, setRes] = useState<Awaited<ReturnType<typeof api.search>> | null>(null)
  const timer = useRef<number>(undefined)

  useEffect(() => {
    clearTimeout(timer.current)
    if (!activeId || !analysis || q.trim().length < 2) { setRes(null); return }
    timer.current = window.setTimeout(() => api.search(activeId, q).then(setRes, () => setRes(null)), 200)
  }, [q, activeId, analysis])

  const [active, setActive] = useState(0)
  useEffect(() => setActive(0), [res])
  const go = (to: string) => { setOpen(false); setQ(''); navigate(to) }
  const items = res ? [
    ...res.endpoints.map((e) => ({ key: e.id, to: `/api-explorer?endpoint=${encodeURIComponent(e.id)}`, icon: <Route size={13} />, label: e.label, sub: e.file })),
    ...res.symbols.map((s) => ({ key: `${s.path}:${s.line}:${s.name}`, to: `/files?path=${encodeURIComponent(s.path)}`, icon: <GitBranch size={13} />, label: s.name, sub: `${s.kind} · ${s.path}:${s.line}` })),
    ...res.files.map((f) => ({ key: f, to: `/files?path=${encodeURIComponent(f)}`, icon: <FileCode2 size={13} />, label: f, sub: '' })),
  ] : []
  const shown = open && !!res
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { setOpen(false); return }
    if (!items.length) return
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setActive((a) => (a + 1) % items.length) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setOpen(true); setActive((a) => (a - 1 + items.length) % items.length) }
    else if (e.key === 'Enter' && shown) { e.preventDefault(); go(items[active].to) }
  }
  return (
    <div className="search" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}>
      <Search size={15} className="search-icon" aria-hidden />
      <input role="combobox" aria-expanded={shown} aria-controls="search-results" aria-autocomplete="list"
        aria-activedescendant={shown && items.length ? `search-opt-${active}` : undefined}
        aria-label="Search files, symbols and endpoints" placeholder={analysis ? 'Search files, symbols, routes…' : 'Analyze a project to search'}
        disabled={!analysis} value={q} onChange={(e) => { setQ(e.target.value); setOpen(true) }} onFocus={() => setOpen(true)} onKeyDown={onKey} />
      {shown && (
        <div className="search-results" role="listbox" id="search-results">
          {!items.length && <div className="muted small pad">No matches.</div>}
          {items.map((it, i) => (
            <button key={it.key} id={`search-opt-${i}`} role="option" aria-selected={i === active} tabIndex={-1}
              className={i === active ? 'active' : ''} onMouseEnter={() => setActive(i)} onClick={() => go(it.to)}>
              {it.icon} {it.label} {it.sub && <span className="muted small">{it.sub}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function Breadcrumb({ path, project }: { path: string; project?: string }) {
  const hit = NAV.flatMap(({ group, items }) => items.map(([to, label]) => ({ group, to, label })))
    .filter((i) => path === i.to || (i.to !== '/' && path.startsWith(i.to + '/')))
    .sort((a, b) => b.to.length - a.to.length)[0]
  const doc = path.startsWith('/docs/') ? decodeURIComponent(path.slice(6)) : null
  if (!hit && !doc) return null
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      <span>{hit?.group ?? 'Documentation'}</span>
      {project && hit?.group !== 'Settings' && <><span aria-hidden>/</span><span>{project}</span></>}
      <span aria-hidden>/</span><span aria-current="page">{doc && !hit?.to.startsWith('/docs/') ? doc : hit?.label ?? doc}</span>
    </nav>
  )
}

export default function Shell({ children }: { children: ReactNode }) {
  const { projects, activeId, setActiveId, active, health, theme, toggleTheme } = useApp()
  const [drawer, setDrawer] = useState(false)
  const location = useLocation()
  useEffect(() => setDrawer(false), [location.pathname])

  return (
    <div className="shell">
      <aside className={`sidebar${drawer ? ' open' : ''}`} aria-label="Main navigation">
        <Link to="/" className="brand"><span className="logo">◎</span> RepoLens</Link>
        <nav>
          {NAV.map(({ group, items }) => (
            <div key={group} className="nav-group">
              <div className="nav-title">{group}</div>
              {items.map(([to, label, Icon]) => (
                <NavLink key={to} to={to} end={to === '/' || to === '/docs' || to === '/projects' || to === '/neo4j'} className="nav-item">
                  <Icon size={16} aria-hidden /> {label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      {drawer && <div className="scrim" onClick={() => setDrawer(false)} />}
      <div className="main-col">
        <header className="topbar">
          <button className="icon menu-btn" aria-label="Open navigation" onClick={() => setDrawer(true)}><Menu size={20} /></button>
          <label className="project-select">
            <span className="sr-only">Active project</span>
            <select value={activeId ?? ''} onChange={(e) => setActiveId(e.target.value || null)} disabled={!projects.length}>
              {!projects.length && <option value="">No projects</option>}
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          {active && <StatusBadge status={active.analysis_status} />}
          <GlobalSearch />
          <div className="spacer" />
          {health && (
            <Link to="/settings/ai" className={`provider ${health.ai.mock ? 'mock' : 'fable'}`} title={health.ai.label}>
              <Activity size={13} /> {health.ai.mock ? 'Mock AI (offline)' : `Fable · ${health.ai.model}`}
            </Link>
          )}
          <button className="icon theme-toggle" onClick={toggleTheme} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`} data-theme-toggle>
            {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
          </button>
          <Link to="/settings/ai" className="icon" aria-label="Settings"><Settings size={18} /></Link>
        </header>
        <main className="content">
          <Breadcrumb path={location.pathname} project={active?.name} />
          {children}
        </main>
      </div>
    </div>
  )
}

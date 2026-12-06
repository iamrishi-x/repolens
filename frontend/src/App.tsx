import { useEffect, useState } from 'react'
import { api, type Health, type Project, type ProjectSummary } from './api'
import DirPicker from './components/DirPicker'
import FolderExplorer from './components/FolderExplorer'
import Architecture from './views/Architecture'
import DocsView from './views/DocsView'
import Overview from './views/Overview'

const TABS = [
  ['overview', 'Overview'], ['architecture', 'Architecture'], ['explorer', 'Folder explorer'], ['docs', 'Documentation'],
] as const
type Tab = (typeof TABS)[number][0]

/** URL hash "#/<projectId>/<tab>" keeps the open project across reloads and makes views linkable. */
const readHash = (): [string, Tab] => {
  const [, id = '', tab = 'overview'] = location.hash.split('/')
  return [id, (TABS.some(([t]) => t === tab) ? tab : 'overview') as Tab]
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [project, setProject] = useState<Project | null>(null)
  const [tab, setTab] = useState<Tab>(readHash()[1])
  const [path, setPath] = useState('')
  const [busy, setBusy] = useState<'' | 'scan' | 'load'>('')
  const [error, setError] = useState('')
  const [picker, setPicker] = useState(false)

  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e))
  const refresh = () => api.projects().then(setProjects, fail)

  const open = async (id: string) => {
    setBusy('load'); setError('')
    try {
      const p = await api.project(id)
      setProject(p); setPath(p.path)
    } catch (e) { fail(e) } finally { setBusy('') }
  }

  useEffect(() => {
    api.health().then(setHealth, fail)
    refresh()
    const [id] = readHash()
    if (id) open(id)
  }, [])

  useEffect(() => {
    history.replaceState(null, '', project ? `#/${project.id}/${tab}` : '#')
  }, [project?.id, tab])

  const scan = async (target: string) => {
    if (!target.trim()) return
    setBusy('scan'); setError('')
    try {
      const p = await api.scan(target)
      setProject(p); setPath(p.path); setTab('overview')
      refresh()
    } catch (e) { fail(e) } finally { setBusy('') }
  }

  const remove = async (s: ProjectSummary) => {
    if (!confirm(`Remove RepoLens' stored analysis for "${s.name}"? Your repository itself is not touched.`)) return
    try {
      await api.remove(s.id)
      if (project?.id === s.id) setProject(null)
      refresh()
    } catch (e) { fail(e) }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand"><span className="logo">◎</span> RepoLens</div>
        <span className="muted small">Codebase documentation generator</span>
        <div className="spacer" />
        {health && (
          <span className={`provider ${health.provider}`} title={health.fable_configured ? 'ANTHROPIC_API_KEY found on the backend' : 'No API key on the backend: docs use the offline mock provider'}>
            AI: {health.provider === 'fable' ? 'Claude Fable 5.2' : 'Mock provider (offline)'}
          </span>
        )}
      </header>

      <div className="layout">
        <aside className="sidebar">
          <form onSubmit={(e) => { e.preventDefault(); scan(path) }}>
            <label htmlFor="path" className="eyebrow">Repository folder</label>
            <input id="path" className="mono" value={path} onChange={(e) => setPath(e.target.value)} placeholder="C:\path\to\your\repo" />
            <div className="row">
              <button type="button" onClick={() => setPicker(true)}>Browse…</button>
              <button type="submit" className="primary grow" disabled={!path.trim() || busy === 'scan'}>
                {busy === 'scan' ? 'Scanning…' : 'Scan repository'}
              </button>
            </div>
          </form>

          <div className="eyebrow">Recent projects</div>
          <ul className="projects">
            {projects.length === 0 && <li className="muted small">Nothing scanned yet.</li>}
            {projects.map((s) => (
              <li key={s.id} className={project?.id === s.id ? 'active' : ''}>
                <button className="link" onClick={() => open(s.id)} title={s.path}>
                  <span className="pname">{s.name}{s.has_docs && <span className="has-docs" title="Documentation generated"> ●</span>}</span>
                  <span className="muted small mono ellipsis">{s.path}</span>
                </button>
                <button className="icon" aria-label={`Remove ${s.name}`} onClick={() => remove(s)}>×</button>
              </li>
            ))}
          </ul>
        </aside>

        <main className="main">
          {error && <div className="alert error">{error}<button className="icon" onClick={() => setError('')} aria-label="Dismiss">×</button></div>}
          {busy === 'load' && <p className="muted">Loading…</p>}
          {!project && busy !== 'load' && (
            <div className="empty">
              <h1>Understand any codebase in minutes</h1>
              <p className="muted">
                Pick a local folder and RepoLens scans it (skipping node_modules, bin, obj, .git, dist, build and virtual
                environments), detects languages, frameworks, modules, routes and data stores, draws the architecture,
                and writes README, ARCHITECTURE and INSTALLATION docs.
              </p>
              <ol className="muted">
                <li>Enter a path or click <strong>Browse…</strong></li>
                <li>Click <strong>Scan repository</strong> (no API key needed)</li>
                <li>Open <strong>Documentation</strong> and generate docs with Claude Fable 5.2 or the offline mock provider</li>
              </ol>
            </div>
          )}
          {project && (
            <>
              <div className="project-head">
                <div>
                  <h1>{project.name}</h1>
                  <div className="muted mono small">{project.path}</div>
                </div>
                <div className="row">
                  <span className="muted small">Scanned {new Date(project.scanned_at).toLocaleString()}</span>
                  <button onClick={() => scan(project.path)} disabled={busy === 'scan'}>{busy === 'scan' ? 'Scanning…' : 'Rescan'}</button>
                </div>
              </div>
              <nav className="tabs" role="tablist">
                {TABS.map(([id, label]) => (
                  <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? 'active' : ''} onClick={() => setTab(id)}>{label}</button>
                ))}
              </nav>
              {tab === 'overview' && <Overview p={project} />}
              {tab === 'architecture' && <Architecture p={project} />}
              {tab === 'explorer' && <FolderExplorer files={project.files} />}
              {tab === 'docs' && (
                <DocsView p={project} health={health} onDocs={(docs) => { setProject({ ...project, docs }); refresh() }} />
              )}
            </>
          )}
        </main>
      </div>

      {picker && <DirPicker initial={path} onClose={() => setPicker(false)} onPick={(p) => { setPath(p); setPicker(false) }} />}
    </div>
  )
}

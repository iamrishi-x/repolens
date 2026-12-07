import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Boxes, Download, FileCode2, FileText, FolderPlus, Languages, Loader2, MessageSquare, Network, Play, Route, Share2,
} from 'lucide-react'
import { api, formatBytes, timeAgo, type DocListing } from '../api'
import Mermaid from '../components/Mermaid'
import { Empty, PageHeader, ProgressBar, Stat, StatusBadge, langColor } from '../components/ui'
import { useApp } from '../state'

export default function Dashboard() {
  const { projects, projectsLoaded, active, analysis, progress, startAnalysis, toast, refreshProjects } = useApp()
  const navigate = useNavigate()
  const [docs, setDocs] = useState<DocListing | null>(null)
  const [generating, setGenerating] = useState(false)

  useEffect(() => {
    setDocs(null)
    if (active?.analysis_id) api.docs(active.id).then(setDocs, () => setDocs(null))
  }, [active?.id, active?.analysis_id])

  if (!projectsLoaded) return <p className="muted"><Loader2 size={14} className="spin" /> Loading…</p>
  if (!projects.length || !active) {
    return (
      <>
        <PageHeader title="Welcome to RepoLens" subtitle="Understand your codebase. Visualize your architecture. Document everything." />
        <div className="onboarding">
          {[['1', 'Add a repository', 'Pick a local folder. RepoLens reads files only and never runs repository code.'],
            ['2', 'Analyze', 'Languages, frameworks, modules, routes, relationships and data stores, with evidence for each finding.'],
            ['3', 'Explore and document', 'Architecture graphs, API explorer, execution flows, docs, and Q&A grounded in your code.']].map(([n, t, d]) => (
            <div className="panel step" key={n}><span className="step-n">{n}</span><h3>{t}</h3><p className="muted">{d}</p></div>
          ))}
        </div>
        <div className="row center"><Link className="button primary lg" to="/projects/new"><FolderPlus size={18} /> Add repository</Link></div>
      </>
    )
  }

  const s = analysis?.stats
  const docCount = docs?.documents.filter((d) => d.exists && d.name.endsWith('.md')).length ?? 0
  const generateReadme = async () => {
    setGenerating(true)
    try {
      await api.generateDocs(active.id, 'auto')
      await refreshProjects()
      toast('Documentation generated.', 'ok')
      navigate('/docs/README.md')
    } catch (e) { toast((e as Error).message, 'error') } finally { setGenerating(false) }
  }

  return (
    <div className="stack">
      <PageHeader title="Dashboard" subtitle="Overview of the active repository, from the latest persisted analysis." />
      <section className="panel project-card">
        <div>
          <h2>{active.name} <StatusBadge status={active.analysis_status} /></h2>
          <div className="mono small muted">{active.root_path}</div>
          <div className="small muted">Last analyzed: {timeAgo(active.analyzed_at)}{active.analysis_message && <> · <span className="warn-text">{active.analysis_message}</span></>}</div>
          {active.analysis_status === 'running' && (
            <div className="progress-wrap"><ProgressBar percent={progress?.percent ?? 0} /><span className="small muted">{progress?.stage} {progress?.message}</span></div>
          )}
        </div>
        <button className="primary" onClick={() => startAnalysis()} disabled={active.analysis_status === 'running'}>
          <Play size={16} /> {active.analyzed_at ? 'Re-analyze' : 'Analyze'}
        </button>
      </section>

      {!s ? (
        active.analysis_status !== 'running' && <Empty title="No analysis yet" action={<button className="primary" onClick={() => startAnalysis()}><Play size={16} /> Analyze now</button>} />
      ) : (
        <>
          <div className="cards">
            <Stat icon={<FileCode2 size={15} />} label="Files scanned" value={s.files} sub={`${s.code_files.toLocaleString()} source · ${s.directories.toLocaleString()} folders · ${formatBytes(s.size_bytes)}`} />
            <Stat icon={<Languages size={15} />} label="Languages" value={analysis!.languages.length} sub={analysis!.languages.slice(0, 3).map((l) => l.name).join(', ')} />
            <Stat icon={<Boxes size={15} />} label="Modules" value={s.modules} sub={`${s.symbols.toLocaleString()} symbols`} />
            <Stat icon={<Route size={15} />} label="API endpoints" value={s.endpoints} />
            <Stat icon={<Share2 size={15} />} label="Relationships" value={s.relationships} sub={`${analysis!.analysis.relationships.filter((r) => r.confidence === 'inferred').length} inferred at module level`} />
            <Stat icon={<FileText size={15} />} label="Documentation" value={`${docCount} / 8`} sub={docs?.meta ? (docs.meta.stale ? 'stale: re-generate' : `by ${docs.meta.provider}`) : 'not generated'} />
          </div>
          {analysis!.warnings.length > 0 && <div className="alert warn">{analysis!.warnings.join(' ')}</div>}

          <div className="grid-2">
            <section className="panel">
              <div className="panel-head"><h3>Architecture preview</h3><Link to="/architecture" className="small">Open explorer →</Link></div>
              <div className="preview"><Mermaid chart={analysis!.analysis.diagrams.architecture} /></div>
            </section>
            <section className="panel">
              <h3>Language distribution <span className="muted small">by lines of code</span></h3>
              <div className="langbar" role="img" aria-label={analysis!.languages.map((l) => `${l.name} ${l.percent}%`).join(', ')}>
                {analysis!.languages.filter((l) => l.percent >= 0.5).map((l) => (
                  <span key={l.name} style={{ width: `${l.percent}%`, background: langColor(l.name) }} title={`${l.name} ${l.percent}%`} />
                ))}
              </div>
              <ul className="legend">
                {analysis!.languages.slice(0, 10).map((l) => (
                  <li key={l.name}><span className="dot" style={{ background: langColor(l.name) }} /> {l.name}<span className="muted"> {l.percent}% · {l.files} files</span></li>
                ))}
              </ul>
              <h4>Frameworks & tools</h4>
              <div className="chips">{analysis!.frameworks.map((f) => <span key={f.name} className="chip" title={`${f.evidence} (${f.package})`}>{f.name}</span>)}</div>
              <h4>Project type</h4>
              <div className="chips">{analysis!.project_types.map((t) => <span key={t} className="chip strong">{t}</span>)}</div>
            </section>
          </div>
        </>
      )}

      <div className="grid-2">
        <section className="panel">
          <h3>Quick actions</h3>
          <div className="actions-grid">
            <Link className="button" to="/projects/new"><FolderPlus size={16} /> Add repository</Link>
            <button onClick={() => startAnalysis()} disabled={active.analysis_status === 'running'}><Play size={16} /> Re-analyze</button>
            <button onClick={generateReadme} disabled={!s || generating} title={!s ? 'Analyze first' : undefined}>
              {generating ? <Loader2 size={16} className="spin" /> : <FileText size={16} />} {generating ? 'Generating…' : 'Generate README'}
            </button>
            <Link className={`button${s ? '' : ' disabled'}`} to="/architecture"><Network size={16} /> Open architecture</Link>
            <Link className={`button${s ? '' : ' disabled'}`} to="/ask"><MessageSquare size={16} /> Ask the codebase</Link>
            {docCount ? <a className="button" href={api.exportUrl(active.id)}><Download size={16} /> Export documentation</a>
              : <button disabled title="Generate documentation first"><Download size={16} /> Export documentation</button>}
          </div>
        </section>
        <section className="panel">
          <h3>Recent activity</h3>
          <ul className="activity">
            {(active.activity ?? []).slice(0, 8).map((a, i) => (
              <li key={i}><span className={`dot kind-${a.kind}`} /> <span>{a.message}</span><span className="muted small">{timeAgo(a.at)}</span></li>
            ))}
            {!active.activity?.length && <li className="muted">No activity yet.</li>}
          </ul>
        </section>
      </div>
    </div>
  )
}

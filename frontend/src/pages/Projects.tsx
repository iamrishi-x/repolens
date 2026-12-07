import { Link, useNavigate } from 'react-router-dom'
import { FolderPlus, Play, Trash2 } from 'lucide-react'
import { api, timeAgo, type ProjectMeta } from '../api'
import { Empty, PageHeader, StatusBadge } from '../components/ui'
import { useApp } from '../state'

export default function Projects() {
  const { projects, projectsLoaded, activeId, setActiveId, startAnalysis, refreshProjects, toast } = useApp()
  const navigate = useNavigate()

  const remove = async (p: ProjectMeta) => {
    if (!confirm(`Remove "${p.name}" from RepoLens?\n\nThis deletes RepoLens' stored analysis and generated docs only. Files in ${p.root_path} are not touched.`)) return
    try {
      await api.removeProject(p.id)
      await refreshProjects()
      toast(`Removed ${p.name} from RepoLens.`, 'ok')
    } catch (e) { toast((e as Error).message, 'error') }
  }

  return (
    <div className="stack">
      <PageHeader title="Projects" subtitle="Local repositories registered with RepoLens. Only these folders are ever read."
        actions={<Link className="button primary" to="/projects/new"><FolderPlus size={16} /> Add repository</Link>} />
      {projectsLoaded && !projects.length ? (
        <Empty title="No projects yet" action={<Link className="button primary" to="/projects/new"><FolderPlus size={16} /> Add repository</Link>} />
      ) : (
        <div className="panel table-wrap">
          <table>
            <thead><tr><th>Project</th><th>Status</th><th>Last analyzed</th><th>Files</th><th>Modules</th><th>Endpoints</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id} className={p.id === activeId ? 'active-row' : ''}>
                  <td>
                    <button className="link strong" onClick={() => { setActiveId(p.id); navigate('/') }}>{p.name}</button>
                    <div className="mono small muted">{p.root_path}</div>
                  </td>
                  <td><StatusBadge status={p.analysis_status} />{p.analysis_message && <div className="small warn-text">{p.analysis_message}</div>}</td>
                  <td>{timeAgo(p.analyzed_at)}</td>
                  <td>{p.summary?.files?.toLocaleString() ?? '—'}</td>
                  <td>{p.summary?.modules ?? '—'}</td>
                  <td>{p.summary?.endpoints ?? '—'}</td>
                  <td className="row end">
                    <button onClick={() => { setActiveId(p.id); startAnalysis(p.id) }} disabled={p.analysis_status === 'running'}><Play size={14} /> Re-analyze</button>
                    <button className="danger" onClick={() => remove(p)} aria-label={`Remove ${p.name}`} disabled={p.analysis_status === 'running'}
                      title={p.analysis_status === 'running' ? 'Wait for the analysis to finish' : undefined}><Trash2 size={14} /> Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

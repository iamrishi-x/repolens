import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FolderOpen, Loader2, ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { PageHeader } from '../components/ui'
import { useApp } from '../state'

export default function AddRepository() {
  const { refreshProjects, setActiveId, toast } = useApp()
  const navigate = useNavigate()
  const [path, setPath] = useState('')
  const [busy, setBusy] = useState<'' | 'pick' | 'add'>('')
  const [error, setError] = useState('')

  const pick = async () => {
    setBusy('pick'); setError('')
    try {
      const r = await api.pickFolder()
      if (r.path) setPath(r.path)
    } catch (e) { setError((e as Error).message) } finally { setBusy('') }
  }

  const add = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy('add'); setError('')
    try {
      const p = await api.addProject(path)
      await refreshProjects()
      setActiveId(p.id)
      toast(`Added ${p.name}. Analysis started.`, 'ok')
      navigate('/')
    } catch (err) { setError((err as Error).message) } finally { setBusy('') }
  }

  return (
    <div className="stack narrow">
      <PageHeader title="Add repository" subtitle="Register a local folder. RepoLens analyzes it in the background." />
      <form className="panel stack" onSubmit={add}>
        <label htmlFor="repo-path" className="eyebrow">Repository folder (absolute path)</label>
        <div className="row">
          <input id="repo-path" className="mono grow" value={path} onChange={(e) => setPath(e.target.value)}
            placeholder="C:\Users\you\projects\my-app" autoFocus />
          <button type="button" onClick={pick} disabled={!!busy}>
            {busy === 'pick' ? <Loader2 size={16} className="spin" /> : <FolderOpen size={16} />} Choose folder…
          </button>
        </div>
        <p className="muted small">“Choose folder…” opens your operating system's folder dialog on this computer (it may appear behind the browser).</p>
        {error && <div className="alert error">{error}</div>}
        <div className="row end">
          <button type="submit" className="primary" disabled={!path.trim() || !!busy}>
            {busy === 'add' ? <Loader2 size={16} className="spin" /> : null} Add and analyze
          </button>
        </div>
      </form>
      <section className="panel">
        <h3><ShieldCheck size={16} /> What RepoLens does with this folder</h3>
        <ul className="plain small">
          <li>Reads files inside the folder only; linked folders that point elsewhere are not followed.</li>
          <li>Never executes repository code, scripts, tests or package managers.</li>
          <li>Skips node_modules, bin, obj, .git, dist, build, coverage, virtual environments and the folders you add in General Settings.</li>
          <li>Never reads .env files, private keys or credential files; secret-looking values are redacted before anything is sent to an AI provider.</li>
          <li>Writes generated docs to RepoLens' own output folder, never into your repository.</li>
        </ul>
      </section>
    </div>
  )
}

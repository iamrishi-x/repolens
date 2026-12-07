import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Copy, Download, FileText, Loader2, RefreshCw, Save, Sparkles } from 'lucide-react'
import { api, timeAgo, type DocListing } from '../api'
import Markdown from '../components/Markdown'
import Mermaid from '../components/Mermaid'
import { PageHeader, RequireAnalysis, download } from '../components/ui'
import { replaceSection, sectionHeadings } from '../lib/markdown'
import { useApp } from '../state'

function GenerateBar({ listing, onDone }: { listing: DocListing | null; onDone: (l: DocListing) => void }) {
  const { activeId, health, toast, refreshProjects } = useApp()
  const [provider, setProvider] = useState('auto')
  const [busy, setBusy] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const willUseAI = provider === 'fable' || (provider === 'auto' && health && !health.ai.mock)
  const edited = Object.keys(listing?.meta?.edited ?? {})

  const generate = async () => {
    if (edited.length && !confirm(`Regenerating replaces your edits in: ${edited.join(', ')}.\nContinue?`)) return
    setBusy(true); setElapsed(0)
    const start = Date.now()
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - start) / 1000)), 1000)
    try {
      onDone(await api.generateDocs(activeId!, provider))
      refreshProjects()
      toast('Documentation generated.', 'ok')
    } catch (e) { toast((e as Error).message, 'error') } finally { clearInterval(timer); setBusy(false) }
  }
  return (
    <section className="panel generate">
      <div>
        <h3>Generate documentation</h3>
        <p className="muted small">
          {willUseAI ? 'Claude Fable writes the prose from scan facts and redacted file excerpts (sent to the provider). Large repos can take a few minutes.'
            : 'Mock mode: documents are written from static analysis only; nothing leaves this machine.'} Evidence tables and diagrams always come from the scan.
        </p>
      </div>
      <div className="row wrap">
        <select value={provider} onChange={(e) => setProvider(e.target.value)} disabled={busy} aria-label="Provider">
          <option value="auto">Auto ({health?.ai.mock ? 'mock' : 'Fable'})</option><option value="fable">Claude Fable</option><option value="mock">Mock (offline)</option>
        </select>
        <button className="primary" onClick={generate} disabled={busy}>
          {busy ? <><Loader2 size={16} className="spin" /> Generating… {elapsed}s</> : <><Sparkles size={16} /> {listing?.meta ? 'Regenerate all' : 'Generate all'}</>}
        </button>
      </div>
    </section>
  )
}

function Studio({ name, listing, setListing }: { name: string; listing: DocListing; setListing: (l: DocListing) => void }) {
  const { activeId, toast } = useApp()
  const navigate = useNavigate()
  const [saved, setSaved] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [mode, setMode] = useState<'split' | 'edit' | 'preview'>('split')
  const [section, setSection] = useState('')
  const [busy, setBusy] = useState<'' | 'save' | 'regen'>('')
  const dirty = saved !== null && draft !== saved
  const isDiagram = name.endsWith('.mmd')

  useEffect(() => {
    setSaved(null); setError('')
    api.doc(activeId!, name).then((d) => { setSaved(d.content); setDraft(d.content) }, (e: Error) => setError(e.message))
  }, [activeId, name, listing.meta?.generated_at])

  useEffect(() => {  // warn before losing unsaved edits
    if (!dirty) return
    const h = (e: BeforeUnloadEvent) => { e.preventDefault() }
    window.addEventListener('beforeunload', h)
    return () => window.removeEventListener('beforeunload', h)
  }, [dirty])

  const save = useCallback(async () => {
    setBusy('save')
    try {
      await api.saveDoc(activeId!, name, draft)
      setSaved(draft)
      setListing(await api.docs(activeId!))
      toast(`Saved ${name}.`, 'ok')
    } catch (e) { toast((e as Error).message, 'error') } finally { setBusy('') }
  }, [activeId, name, draft, setListing, toast])

  useEffect(() => {
    const h = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (dirty) save() } }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [dirty, save])

  const regenerate = async (whole: boolean) => {
    setBusy('regen')
    try {
      const fresh = (await api.regenerateDoc(activeId!, name, 'auto')).content
      if (whole) { setDraft(fresh); toast('Document regenerated in the editor. Review and save to keep it.', 'info'); return }
      const next = replaceSection(draft, fresh, section)
      if (next === null) toast(`Section "${section}" is not in the regenerated document.`, 'error')
      else { setDraft(next); toast(`Section "${section}" regenerated. Save to keep it.`, 'info') }
    } catch (e) { toast((e as Error).message, 'error') } finally { setBusy('') }
  }

  const switchTo = (n: string) => { if (!dirty || confirm('Discard unsaved changes?')) navigate(`/docs/${n}`) }
  const headings = sectionHeadings(draft)
  return (
    <div className="studio">
      <nav className="panel doc-list" aria-label="Documents">
        {listing.documents.map((d) => (
          <button key={d.name} className={`doc-item${d.name === name ? ' active' : ''}`} onClick={() => switchTo(d.name)} disabled={!d.exists}>
            <FileText size={14} /> <span className="ellipsis">{d.name}</span>
            {d.edited_at && <span className="tiny warn-text" title={`edited ${timeAgo(d.edited_at)}`}>edited</span>}
          </button>
        ))}
      </nav>
      <section className="panel doc-main">
        <div className="toolbar">
          <span className="mono strong">{name}{dirty && <span className="warn-text"> • unsaved</span>}</span>
          <div className="spacer" />
          {!isDiagram && (
            <div className="segmented" role="tablist" aria-label="Layout">
              {(['edit', 'split', 'preview'] as const).map((m) => <button key={m} className={mode === m ? 'active' : ''} onClick={() => setMode(m)}>{m}</button>)}
            </div>
          )}
          <button className="primary" onClick={save} disabled={!dirty || !!busy} title="Ctrl+S">{busy === 'save' ? <Loader2 size={14} className="spin" /> : <Save size={14} />} Save</button>
          {!isDiagram && (
            <>
              <select value={section} onChange={(e) => setSection(e.target.value)} aria-label="Section to regenerate">
                <option value="">Section…</option>{headings.map((h) => <option key={h}>{h}</option>)}
              </select>
              <button onClick={() => regenerate(false)} disabled={!section || !!busy} title="Replace the selected section with freshly generated content">
                {busy === 'regen' ? <Loader2 size={14} className="spin" /> : <RefreshCw size={14} />} Regenerate section
              </button>
            </>
          )}
          <button onClick={() => regenerate(true)} disabled={!!busy}><RefreshCw size={14} /> Regenerate doc</button>
          <button onClick={() => navigator.clipboard.writeText(draft).then(() => toast('Copied to clipboard.', 'ok'))}><Copy size={14} /> Copy</button>
          <button onClick={() => download(name, draft)}><Download size={14} /> Export</button>
          <a className="button" href={api.exportUrl(activeId!)}><Download size={14} /> Export all (.zip)</a>
        </div>
        {error && <div className="alert error">{error}</div>}
        {saved === null && !error ? <p className="muted"><Loader2 size={14} className="spin" /> Loading…</p> : !error && (
          isDiagram ? (
            <div className="editor-split">
              <textarea className="editor" value={draft} onChange={(e) => setDraft(e.target.value)} spellCheck={false} aria-label="Diagram source" />
              <div className="preview-pane"><Mermaid chart={draft} /></div>
            </div>
          ) : (
            <div className={`editor-split ${mode}`}>
              {mode !== 'preview' && <textarea className="editor" value={draft} onChange={(e) => setDraft(e.target.value)} spellCheck={false} aria-label={`${name} Markdown`} />}
              {mode !== 'edit' && <div className="preview-pane"><Markdown source={draft} onLink={(href) => (listing.documents.some((d) => d.name === href) ? (switchTo(href), true) : false)} /></div>}
            </div>
          )
        )}
      </section>
    </div>
  )
}

function DocsView() {
  const { activeId, analysis } = useApp()
  const params = useParams()
  const name = params['*'] || ''
  const [listing, setListing] = useState<DocListing | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { if (activeId) api.docs(activeId).then(setListing, (e: Error) => setError(e.message)) }, [activeId, analysis?.analysis_id])

  if (error) return <div className="alert error">{error}</div>
  if (!listing) return <p className="muted"><Loader2 size={14} className="spin" /> Loading…</p>
  const m = listing.meta
  return (
    <div className="stack">
      {(!name || !m) && <GenerateBar listing={listing} onDone={setListing} />}
      {m && (
        <div className="docs-meta small">
          <span>Generated {timeAgo(m.generated_at)} by <strong>{m.provider === 'mock' ? 'mock provider (static analysis only)' : m.model}</strong></span>
          {m.stale && <span className="warn-text">Stale: the project was re-analyzed after generation.</span>}
          {m.warning && <span className="warn-text">{m.warning}</span>}
          {m.missing_sections.length > 0 && <span className="warn-text">Filled from static analysis: {m.missing_sections.join(', ')}</span>}
          <span className="muted">Saved under <span className="mono">{listing.output_dir}</span> (never inside your repository)</span>
        </div>
      )}
      {!m ? <p className="muted">No documentation yet. Generate it above; it does not need an AI key.</p>
        : name ? (listing.documents.some((d) => d.name === name && d.exists) ? <Studio name={name} listing={listing} setListing={setListing} /> :
          <div className="alert error">Unknown or missing document: {name}</div>)
          : (
            <div className="doc-cards">
              {listing.documents.filter((d) => d.exists).map((d) => (
                <Link key={d.name} to={`/docs/${d.name}`} className="panel doc-card">
                  <FileText size={18} /><div><strong>{d.title}</strong><div className="mono tiny muted">{d.name}</div></div>
                  {d.edited_at && <span className="tiny warn-text">edited {timeAgo(d.edited_at)}</span>}
                </Link>
              ))}
            </div>
          )}
      {m && name && <GenerateBar listing={listing} onDone={setListing} />}
    </div>
  )
}

export default function Docs() {
  return (
    <>
      <PageHeader title="Documentation" subtitle="Generated, editable Markdown grounded in the scan. Edits are saved to RepoLens' output folder." />
      <RequireAnalysis><DocsView /></RequireAnalysis>
    </>
  )
}

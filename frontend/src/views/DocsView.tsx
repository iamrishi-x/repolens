import { useState } from 'react'
import { api, type Docs, type Health, type Project } from '../api'
import Markdown from '../components/Markdown'
import Mermaid from '../components/Mermaid'

function download(name: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type: 'text/markdown' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name.split('/').pop() })
  a.click()
  URL.revokeObjectURL(url)
}

export default function DocsView({ p, health, onDocs }: { p: Project; health: Health | null; onDocs: (d: Docs) => void }) {
  const [provider, setProvider] = useState('auto')
  const [busy, setBusy] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState('')
  const [current, setCurrent] = useState('README.md')
  const [raw, setRaw] = useState(false)
  const [copied, setCopied] = useState(false)
  const docs = p.docs
  const willUseFable = provider === 'fable' || (provider === 'auto' && health?.provider === 'fable')

  const generate = async () => {
    setBusy(true); setError(''); setElapsed(0)
    const start = Date.now()
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - start) / 1000)), 1000)
    try {
      onDocs(await api.generate(p.id, provider))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      clearInterval(timer); setBusy(false)
    }
  }

  const names = docs ? Object.keys(docs.files) : []
  const name = names.includes(current) ? current : 'README.md'
  const content = docs?.files[name] ?? ''

  return (
    <div className="stack">
      <section className="panel generate">
        <div>
          <h3>Generate documentation</h3>
          <p className="muted small">
            {willUseFable
              ? 'Claude Fable 5.2 writes the prose from the scan facts and file excerpts (secrets redacted). Large repos can take a few minutes.'
              : 'The offline mock provider writes docs from static analysis only. Set ANTHROPIC_API_KEY on the backend to use Fable.'}
          </p>
        </div>
        <div className="row">
          <label className="small muted" htmlFor="provider">Provider</label>
          <select id="provider" value={provider} onChange={(e) => setProvider(e.target.value)} disabled={busy}>
            <option value="auto">Auto ({health?.provider === 'fable' ? 'Fable 5.2' : 'mock'})</option>
            <option value="fable">Claude Fable 5.2</option>
            <option value="mock">Mock (offline)</option>
          </select>
          <button className="primary" onClick={generate} disabled={busy}>
            {busy ? `Generating… ${elapsed}s` : docs ? 'Regenerate' : 'Generate docs'}
          </button>
        </div>
      </section>

      {error && <div className="alert error">{error}{willUseFable && ' You can switch the provider to Mock to keep going offline.'}</div>}

      {docs && (
        <>
          <div className="docs-meta small">
            <span>Generated {new Date(docs.generated_at).toLocaleString()} by <strong>{docs.provider === 'fable' ? docs.model : 'mock provider'}</strong></span>
            {docs.stale && <span className="alert-inline warn">Stale: the project was rescanned after these docs were generated.</span>}
            {docs.warning && <span className="alert-inline warn">{docs.warning}</span>}
            {docs.missing_sections.length > 0 && (
              <span className="alert-inline warn">Filled from static analysis: {docs.missing_sections.join(', ')}</span>
            )}
          </div>
          <div className="doc-toolbar">
            <nav className="subtabs">
              {names.map((n) => <button key={n} className={n === name ? 'active' : ''} onClick={() => setCurrent(n)}>{n}</button>)}
            </nav>
            <div className="row">
              {!name.endsWith('.mmd') && <button onClick={() => setRaw(!raw)}>{raw ? 'Preview' : 'Raw'}</button>}
              <button onClick={() => navigator.clipboard.writeText(content).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500) })}>
                {copied ? 'Copied' : 'Copy'}
              </button>
              <button onClick={() => download(name, content)}>Download</button>
              <a className="button primary" href={api.exportUrl(p.id)}>Export all (.zip)</a>
            </div>
          </div>
          <section className="panel doc">
            {name.endsWith('.mmd') ? (<><Mermaid chart={content} /><pre className="raw">{content}</pre></>)
              : raw ? <pre className="raw">{content}</pre>
                : <Markdown source={content} onLink={(href) => (names.includes(href) ? (setCurrent(href), true) : false)} />}
          </section>
        </>
      )}
      {!docs && !busy && <p className="muted">No documentation yet for this project.</p>}
    </div>
  )
}

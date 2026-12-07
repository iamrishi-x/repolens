import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Target } from 'lucide-react'
import { api, type Analysis, type Module } from '../api'
import Markdown from '../components/Markdown'
import { Badge, Method, PageHeader, RequireAnalysis, SortHeader, useSort } from '../components/ui'
import { useApp } from '../state'

/** The "### `path`" block for a module inside the generated MODULES.md "Module details" section. */
function explanationFor(doc: string, path: string): string | null {
  const start = doc.indexOf('## Module details')
  if (start < 0) return null
  const body = doc.slice(start, doc.indexOf('\n## ', start + 5) > 0 ? doc.indexOf('\n## ', start + 5) : undefined)
  const marker = `### \`${path}\``
  const i = body.indexOf(marker)
  if (i < 0) return null
  const next = body.indexOf('\n### ', i + marker.length)
  return body.slice(i + marker.length, next > 0 ? next : undefined).trim()
}

function ModuleDetail({ a, m, explanation }: { a: Analysis; m: Module; explanation: string | null }) {
  const files = a.files.filter((f) => f.path === m.path || f.path.startsWith(m.path + '/') || (m.path === '.' && !f.path.includes('/')))
  const keySymbols = files.filter((f) => m.key_files.includes(f.path)).flatMap((f) => (f.symbols ?? []).slice(0, 6).map((s) => ({ ...s, path: f.path }))).slice(0, 24)
  const out = a.analysis.relationships.filter((r) => r.from === m.path)
  const inc = a.analysis.relationships.filter((r) => r.to === m.path)
  const eps = a.analysis.endpoints.filter((e) => e.module === m.path)
  return (
    <div className="stack-sm">
      <div className="row wrap between">
        <h2 className="mono">{m.name}</h2>
        <Link className="button sm" to={`/impact?type=module&target=${encodeURIComponent(m.path)}`}><Target size={13} /> Impact analysis</Link>
      </div>
      <div><span className={`kind ${m.kind}`}>{m.kind}</span> <Badge value={m.kind_confidence} title={m.kind_evidence} /> <span className="small muted">{m.kind_evidence}</span></div>
      <div className="kv">
        <span>Files</span><span>{m.files} ({m.code_files} source, {m.test_files} tests)</span>
        <span>Lines</span><span>{m.lines.toLocaleString()}</span>
        <span>Symbols</span><span>{m.symbols.toLocaleString()}</span>
        <span>Languages</span><span>{m.languages.join(', ') || '—'}</span>
        <span>Data stores</span><span>{m.databases.join(', ') || 'none detected'}</span>
      </div>
      <h4>Explanation</h4>
      {explanation ? <Markdown source={explanation} /> :
        <p className="small muted">Generate documentation to get a written explanation. Detected roles: {Object.entries(m.roles).map(([r, n]) => `${n} ${r}`).join(', ') || 'none'}.</p>}
      <h4>Depends on ({out.length})</h4>
      <ul className="plain small">{out.map((r, i) => <li key={i}><span className="mono">{r.to.replace(/^db:/, '')}</span> · {r.type}{r.count > 1 ? ` ×${r.count}` : ''} <Badge value={r.confidence} /> <div className="tiny mono muted">{r.evidence[0]}</div></li>)}{!out.length && <li className="muted">Nothing detected</li>}</ul>
      <h4>Used by ({inc.length})</h4>
      <ul className="plain small">{inc.map((r, i) => <li key={i}><span className="mono">{r.from}</span> · {r.type}{r.count > 1 ? ` ×${r.count}` : ''} <Badge value={r.confidence} /></li>)}{!inc.length && <li className="muted">Nothing detected</li>}</ul>
      <h4>Endpoints ({eps.length})</h4>
      <ul className="plain small">{eps.slice(0, 30).map((e) => <li key={e.id}><Method m={e.method} /> <Link to={`/api-explorer?endpoint=${encodeURIComponent(e.id)}`} className="mono">{e.path}</Link></li>)}{!eps.length && <li className="muted">None</li>}</ul>
      <h4>Key symbols</h4>
      <ul className="plain small mono">{keySymbols.map((s) => <li key={`${s.path}:${s.line}:${s.name}`}>{s.name} <span className="muted">{s.kind} · {s.path}:{s.line}</span></li>)}{!keySymbols.length && <li className="muted">None extracted</li>}</ul>
      <h4>Files ({files.length})</h4>
      <ul className="plain small mono file-list">{files.slice(0, 200).map((f) => <li key={f.path}><Link to={`/files?path=${encodeURIComponent(f.path)}`}>{f.path}</Link></li>)}</ul>
    </div>
  )
}

function ModulesView({ a }: { a: Analysis }) {
  const { activeId } = useApp()
  const [q, setQ] = useState('')
  const [kind, setKind] = useState('')
  const [sel, setSel] = useState<string>(a.analysis.modules[0]?.path ?? '')
  const [doc, setDoc] = useState<string | null>(null)
  useEffect(() => {
    setDoc(null)
    if (!activeId) return
    api.docs(activeId)  // only fetch MODULES.md when it has been generated (avoids a 404 per visit)
      .then((l) => (l.documents.some((d) => d.name === 'MODULES.md' && d.exists) ? api.doc(activeId, 'MODULES.md') : null))
      .then((d) => setDoc(d?.content ?? null), () => setDoc(null))
  }, [activeId, a.analysis_id])
  const kinds = [...new Set(a.analysis.modules.map((m) => m.kind))]
  const list = useMemo(() => a.analysis.modules.filter((m) => (!kind || m.kind === kind) && (!q || m.name.toLowerCase().includes(q.toLowerCase()))), [a, q, kind])
  const m = a.analysis.modules.find((x) => x.path === sel)
  const deps = (p: string) => [a.analysis.relationships.filter((r) => r.from === p).length, a.analysis.relationships.filter((r) => r.to === p).length]
  type Col = 'name' | 'kind' | 'code_files' | 'symbols' | 'endpoints' | 'deps'
  const { sorted, sort, toggle } = useSort<Module, Col>(list, 'name', (x, k) => (k === 'deps' ? deps(x.path)[0] + deps(x.path)[1] : x[k]))
  return (
    <div className="split">
      <section className="panel">
        <div className="row wrap">
          <input className="grow" placeholder="Search modules…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search modules" />
          <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Filter by kind"><option value="">All kinds</option>{kinds.map((k) => <option key={k}>{k}</option>)}</select>
        </div>
        <div className="table-wrap tall">
          <table>
            <thead><tr>{([['name', 'Module'], ['kind', 'Kind'], ['code_files', 'Files'], ['symbols', 'Symbols'], ['endpoints', 'APIs'], ['deps', 'Deps / used by']] as [Col, string][])
              .map(([k, label]) => <SortHeader key={k} k={k} label={label} sort={sort} toggle={toggle} />)}</tr></thead>
            <tbody>
              {sorted.map((x) => {
                const [o, i] = deps(x.path)
                return (
                  <tr key={x.id} className={x.path === sel ? 'active-row' : ''} onClick={() => setSel(x.path)} tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && setSel(x.path)}>
                    <td className="mono">{x.name}</td><td><span className={`kind ${x.kind}`}>{x.kind}</span>{x.kind_confidence === 'inferred' && <span className="warn-text"> ?</span>}</td>
                    <td>{x.code_files}</td><td>{x.symbols}</td><td>{x.endpoints || ''}</td><td>{o} / {i}</td>
                  </tr>
                )
              })}
              {!list.length && <tr><td colSpan={6} className="muted">No modules match.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      <section className="panel">{m ? <ModuleDetail a={a} m={m} explanation={doc ? explanationFor(doc, m.path) : null} /> : <p className="muted">Select a module.</p>}</section>
    </div>
  )
}

export default function Modules() {
  const { analysis } = useApp()
  return (
    <>
      <PageHeader title="Modules" subtitle="Top-level parts of the repository with their responsibilities, APIs and dependencies." />
      <RequireAnalysis>{analysis && <ModulesView a={analysis} />}</RequireAnalysis>
    </>
  )
}

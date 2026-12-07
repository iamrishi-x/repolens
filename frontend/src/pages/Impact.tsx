import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Info, Loader2, Target } from 'lucide-react'
import { api, type Analysis, type ImpactResult } from '../api'
import GraphCanvas, { Legend } from '../components/GraphCanvas'
import { Method, PageHeader, Pager, RequireAnalysis, Stat, usePaged } from '../components/ui'
import { useApp } from '../state'

type Kind = 'file' | 'module' | 'endpoint' | 'symbol'

function options(a: Analysis, kind: Kind): { value: string; label: string }[] {
  if (kind === 'module') return a.analysis.modules.map((m) => ({ value: m.path, label: m.name }))
  if (kind === 'endpoint') return a.analysis.endpoints.map((e) => ({ value: e.id, label: `${e.method} ${e.path} (${e.file})` }))
  if (kind === 'symbol') return a.files.flatMap((f) => (f.symbols ?? []).map((s) => ({ value: `${f.path}::${s.name}`, label: `${s.name} — ${f.path}:${s.line}` }))).slice(0, 20000)
  return a.files.filter((f) => f.language && !f.skipped).map((f) => ({ value: f.path, label: f.path }))
}

function ImpactView({ a }: { a: Analysis }) {
  const { activeId } = useApp()
  const [params, setParams] = useSearchParams()
  const [kind, setKind] = useState<Kind>((params.get('type') as Kind) || 'file')
  const [text, setText] = useState('')
  const [result, setResult] = useState<ImpactResult | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const opts = useMemo(() => options(a, kind), [a, kind])
  const dependents = useMemo(() => (result ? [...result.direct, ...result.indirect] : []), [result])
  const depPage = usePaged(dependents, 50)

  const run = async (k: Kind, target: string) => {
    setBusy(true); setError('')
    try { setResult(await api.impact(activeId!, k, target)) } catch (e) { setResult(null); setError((e as Error).message) } finally { setBusy(false) }
  }
  useEffect(() => {
    const t = params.get('target'), k = params.get('type') as Kind | null
    if (t && k) { setKind(k); setText(options(a, k).find((o) => o.value === t)?.label ?? t); run(k, t) }
  }, [params.get('target'), params.get('type'), a.analysis_id])

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    const hit = opts.find((o) => o.label === text || o.value === text)
    if (!hit) { setError('Pick a value from the suggestions.'); return }
    setParams({ type: kind, target: hit.value })
  }

  const graph = useMemo(() => {
    if (!result) return null
    const tid = 'target'
    const nodes = [{ id: tid, label: result.target.label.split('/').pop() ?? '', type: 'target', sub: result.target.type }]
    const edges = []
    const all = [...result.direct, ...result.indirect]
    if (all.length > 30) {  // too many files to read as a graph: one node per module, sized by file count
      const mods = [...a.analysis.modules].sort((x, y) => y.path.length - x.path.length)
      const moduleOf = (p: string) => mods.find((m) => p === m.path || p.startsWith(m.path + '/'))?.path ?? '(root files)'
      const groups = new Map<string, number>()
      for (const d of all) groups.set(moduleOf(d.path), (groups.get(moduleOf(d.path)) ?? 0) + 1)
      for (const [m, n] of groups) {
        nodes.push({ id: `m:${m}`, label: m, type: 'dependent', sub: `${n} dependent file${n > 1 ? 's' : ''}` })
        edges.push({ id: `m:${m}->t`, source: `m:${m}`, target: tid, type: 'depends on', confidence: 'confirmed', label: `${n} files` })
      }
      return { nodes, edges }
    }
    const shown = new Set(all.map((d) => d.path))
    for (const d of all) {
      nodes.push({ id: d.path, label: d.path.split('/').pop() ?? d.path, type: 'dependent', sub: `depth ${d.depth}` })
      const via = result.target.files.includes(d.via) || !shown.has(d.via) ? tid : d.via
      edges.push({ id: `${d.path}->${via}`, source: d.path, target: via, type: 'depends on', confidence: 'confirmed' })
    }
    return { nodes, edges }
  }, [result])

  return (
    <div className="stack">
      <form className="panel row wrap" onSubmit={submit}>
        <select value={kind} onChange={(e) => { setKind(e.target.value as Kind); setText('') }} aria-label="Target type">
          <option value="file">File</option><option value="module">Module</option><option value="endpoint">Endpoint</option><option value="symbol">Class / function</option>
        </select>
        <input className="grow" list="impact-options" value={text} onChange={(e) => setText(e.target.value)} placeholder={`Choose a ${kind}…`} aria-label="Target" />
        <datalist id="impact-options">{opts.slice(0, 3000).map((o) => <option key={o.value} value={o.label} />)}</datalist>
        <button className="primary" type="submit" disabled={busy || !text}>{busy ? <Loader2 size={16} className="spin" /> : <Target size={16} />} Analyze impact</button>
      </form>
      {error && <div className="alert error">{error}</div>}
      {result && (<>
        <div className="alert info small"><Info size={14} /> {result.label}</div>
        <div className="cards">
          <Stat label="Direct dependents" value={result.direct.length} />
          <Stat label="Indirect dependents" value={result.indirect.length} />
          <Stat label="Affected endpoints" value={result.endpoints.length} />
          <Stat label="Related tests" value={result.tests.length} />
          <Stat label="Modules touched" value={result.modules.length} />
        </div>
        {graph && graph.nodes.length > 1 && (
          <section className="panel"><h3>Dependents graph</h3><GraphCanvas nodes={graph.nodes} edges={graph.edges} height={420} exportName={`${a.name}-impact`} /><Legend types={['target', 'dependent']} /></section>
        )}
        <div className="grid-2">
          <section className="panel">
            <h3>Dependents</h3>
            <div className="table-wrap">
              <table><thead><tr><th>File</th><th>Depth</th><th>Via</th></tr></thead><tbody>
                {depPage.rows.map((d) => <tr key={d.path}><td className="mono small"><Link to={`/files?path=${encodeURIComponent(d.path)}`}>{d.path}</Link></td><td>{d.depth}</td><td className="mono tiny muted">{d.via}</td></tr>)}
                {!result.direct.length && !result.indirect.length && <tr><td colSpan={3} className="muted">No dependents found through imports.</td></tr>}
              </tbody></table>
            </div>
            <Pager p={depPage} />
            {result.callers.length > 0 && (<><h4>Known callers</h4><ul className="plain mono small">{result.callers.map((c, i) => <li key={i}>{c.from} <span className="muted">line {c.line}</span></li>)}</ul></>)}
          </section>
          <section className="panel">
            <h3>Affected endpoints</h3>
            <ul className="plain small">{result.endpoints.map((e) => <li key={e.id}><Method m={e.method} /> <Link className="mono" to={`/api-explorer?endpoint=${encodeURIComponent(e.id)}`}>{e.path}</Link></li>)}{!result.endpoints.length && <li className="muted">None</li>}</ul>
            <h4>Related tests</h4>
            <ul className="plain small mono">{result.tests.map((t) => <li key={t}>{t}</li>)}{!result.tests.length && <li className="muted">None found</li>}</ul>
            <h4>Modules</h4>
            <div className="chips">{result.modules.map((m) => <span key={m} className="chip">{m}</span>)}</div>
            <h4>Documentation mentioning the target</h4>
            <ul className="plain small">{result.docs.map((d) => <li key={d}><Link to={`/docs/${d}`}>{d}</Link></li>)}{!result.docs.length && <li className="muted">None (generate docs to link them)</li>}</ul>
          </section>
        </div>
      </>)}
    </div>
  )
}

export default function Impact() {
  const { analysis } = useApp()
  return (
    <>
      <PageHeader title="Impact Analysis" subtitle="Estimated blast radius of changing a file, module, endpoint or function." />
      <RequireAnalysis>{analysis && <ImpactView a={analysis} />}</RequireAnalysis>
    </>
  )
}

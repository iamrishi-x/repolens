import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Info, Loader2 } from 'lucide-react'
import { api, type Analysis, type Flow } from '../api'
import GraphCanvas, { Legend } from '../components/GraphCanvas'
import { Badge, Empty, Method, PageHeader, RequireAnalysis } from '../components/ui'
import { useApp } from '../state'

function FlowsView({ a }: { a: Analysis }) {
  const { activeId } = useApp()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [flow, setFlow] = useState<Flow | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const id = params.get('endpoint')

  useEffect(() => {
    if (!id || !activeId) { setFlow(null); return }
    setLoading(true); setError('')
    api.flow(activeId, id).then(setFlow, (e: Error) => { setFlow(null); setError(e.message) }).finally(() => setLoading(false))
  }, [id, activeId, a.analysis_id])

  const eps = a.analysis.endpoints.filter((e) => !q || `${e.method} ${e.path} ${e.file}`.toLowerCase().includes(q.toLowerCase()))
  if (!a.analysis.endpoints.length) return <Empty title="No endpoints to trace">Execution flows start from a detected HTTP endpoint.</Empty>
  const nodes = flow?.nodes.map((n) => ({ id: n.id, label: n.label, type: n.type, confidence: n.confidence, sub: n.path ? `${n.path}${n.line ? `:${n.line}` : ''}` : n.detail ?? '' })) ?? []
  const edges = flow?.edges.map((e, i) => ({ id: `f${i}`, source: e.source, target: e.target, type: e.type, confidence: e.confidence, label: e.type, evidence: [e.evidence] })) ?? []

  return (
    <div className="three-pane">
      <aside className="panel pane-left">
        <div className="eyebrow">Endpoints</div>
        <input className="filter" placeholder="Filter…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter endpoints" />
        <ul className="plain node-list">
          {eps.slice(0, 400).map((e) => (
            <li key={e.id}><button className={`link${e.id === id ? ' strong' : ''}`} onClick={() => setParams({ endpoint: e.id })}><Method m={e.method} /> <span className="mono small">{e.path}</span></button></li>
          ))}
        </ul>
      </aside>
      <section className="panel pane-center">
        <div className="alert info small"><Info size={14} /> {flow?.label ?? 'Static analysis — not a runtime trace. Pick an endpoint to see the path RepoLens can prove from the code.'}</div>
        {loading && <p className="muted"><Loader2 size={14} className="spin" /> Tracing…</p>}
        {error && <div className="alert error">{error}</div>}
        {flow && <><GraphCanvas nodes={nodes} edges={edges} height="calc(100vh - 300px)" exportName={`${a.name}-flow`} /><Legend types={[...new Set(nodes.map((n) => n.type))]} /></>}
        {!id && <Empty title="Choose an endpoint" />}
      </section>
      <aside className="panel pane-right">
        {flow ? (<>
          <h3><Method m={flow.endpoint.method} /> <span className="mono break">{flow.endpoint.path}</span></h3>
          <ol className="steps">
            {flow.edges.map((e, i) => {
              const t = flow.nodes.find((n) => n.id === e.target)
              return (
                <li key={i}>
                  <div><strong>{t?.label}</strong> <span className="muted small">{e.type}</span> <Badge value={e.confidence} /></div>
                  {t?.path && <Link className="mono tiny" to={`/files?path=${encodeURIComponent(t.path)}`}>{t.path}{t.line ? `:${t.line}` : ''}</Link>}
                  <div className="tiny muted">{e.evidence}</div>
                </li>
              )
            })}
          </ol>
          {flow.edges.length <= 1 && <p className="small muted">No further steps could be proven statically (non-Python handlers only get file-level import steps).</p>}
        </>) : <p className="muted small">Steps, source locations and evidence appear here.</p>}
      </aside>
    </div>
  )
}

export default function Flows() {
  const { analysis } = useApp()
  return (
    <>
      <PageHeader title="Execution Flows" subtitle="Statically inferred path from an endpoint through handlers, services and data access." />
      <RequireAnalysis>{analysis && <FlowsView a={analysis} />}</RequireAnalysis>
    </>
  )
}

import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Loader2, Play, UploadCloud } from 'lucide-react'
import { neo, type NeoResult, type NeoStatus, type SyncPlan, type SyncProgress } from '../apiGraph'
import GraphCanvas, { Legend } from '../components/GraphCanvas'
import { Empty, PageHeader, ProgressBar, RequireAnalysis } from '../components/ui'
import { neoToGraph } from '../lib/neo'
import { useApp } from '../state'

const MODES: [string, string, string[]][] = [  // Phase 9 graph modes -> query templates
  ['project_overview', 'Full knowledge graph (summary)', []], ['module_dependencies', 'Repository structure / modules', ['depth']],
  ['frontend_backend', 'Frontend / Backend', []], ['api_endpoints', 'API relationships', []], ['service_dependencies', 'Service dependencies', ['depth']],
  ['database_lineage', 'Database lineage', ['depth']], ['table_access', 'Table access (SQL)', []], ['auth_relationships', 'Authentication flow', []], ['test_traceability', 'Test traceability', []],
  ['circular_dependencies', 'Circular dependencies', ['depth']], ['impact', 'Impact of a file / symbol', ['name', 'depth']],
  ['dependencies_of', 'Dependency chain of X', ['name', 'depth']], ['shortest_path', 'Shortest path A → B', ['from', 'to']],
  ['class_relationships', 'Class & method relationships', ['name']], ['endpoint_callers', 'Who calls an endpoint', ['name']],
]

function SyncPanel({ status }: { status: NeoStatus }) {
  const { activeId, active, toast, refreshProjects } = useApp()
  const [plan, setPlan] = useState<SyncPlan | null>(null)
  const [progress, setProgress] = useState<SyncProgress | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (activeId) neo.syncProgress(activeId).then(setProgress, () => {}) }, [activeId])

  const dryRun = async () => {
    setBusy(true); setError('')
    try { setPlan(await neo.plan(activeId!)) } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const confirmSync = async () => {
    if (!plan) return
    if (!confirm(`Write ${plan.scope.nodes.toLocaleString()} nodes and ${plan.scope.relationships.toLocaleString()} relationships for "${active?.name}" to ${plan.target.uri} / ${plan.target.database}?`)) return
    try {
      setProgress(await neo.sync(activeId!, plan.token))
      const tick = async () => {
        const p = await neo.syncProgress(activeId!)
        setProgress(p)
        if (p.status === 'running') setTimeout(tick, 600)
        else { toast(p.status === 'completed' ? 'Graph sync completed.' : `Graph sync failed: ${p.error}`, p.status === 'completed' ? 'ok' : 'error'); refreshProjects(); setPlan(null) }
      }
      tick()
    } catch (e) { setError((e as Error).message) }
  }
  const report = (progress?.report ?? progress?.last) as Record<string, unknown> | undefined
  return (
    <section className="panel stack-sm">
      <h3><UploadCloud size={16} /> Sync {active?.name} to Neo4j</h3>
      <p className="small muted">Idempotent MERGE of namespaced RepoLens nodes (label <span className="mono">RepoLens</span>, key <span className="mono">repolens_id</span>).
        Existing nodes are never merged into, edited or deleted. A dry run comes first; writing needs your confirmation{status.allow_writes ? '' : ' and writes must be enabled in Neo4j → Connection'}.</p>
      <div className="row wrap">
        <button onClick={dryRun} disabled={busy}>{busy ? <Loader2 size={14} className="spin" /> : <Play size={14} />} Dry run</button>
        <button className="primary" onClick={confirmSync} disabled={!plan || !status.allow_writes || progress?.status === 'running'}
          title={!status.allow_writes ? 'Enable writes in Neo4j → Connection first' : undefined}>Confirm & sync</button>
      </div>
      {error && <div className="alert error">{error}</div>}
      {progress?.status === 'running' && <><ProgressBar percent={progress.percent ?? 0} /><span className="small muted">{progress.stage}</span></>}
      {plan && (
        <div className="stack-sm">
          <div className="kv"><span>Target</span><span className="mono">{plan.target.uri} / {plan.target.database}</span>
            <span>Scope</span><span>{plan.scope.nodes.toLocaleString()} nodes, {plan.scope.relationships.toLocaleString()} relationships</span>
            <span>Existing</span><span>{plan.existing_repolens_nodes.this_project.toLocaleString()} RepoLens nodes for this project; other projects: {plan.existing_repolens_nodes.other_projects.map((o) => `${o.project} (${o.c})`).join(', ') || 'none'} (untouched)</span>
            <span>Schema changes</span><span className="mono small">{plan.schema_changes.join('; ') || 'none'}</span></div>
          <div className="chips">{Object.entries(plan.scope.by_label).map(([k, v]) => <span className="chip" key={k}>{k} {v}</span>)}{Object.entries(plan.scope.by_type).map(([k, v]) => <span className="chip dim" key={k}>{k} {v}</span>)}</div>
          {plan.conflicts.map((c) => <div key={c.kind} className="alert warn small"><AlertTriangle size={14} /> <b>{c.kind}</b>: {JSON.stringify(c.detail)} — {c.resolution}</div>)}
        </div>
      )}
      {report && (
        <div className="small muted">Last sync {String(report.synced_at ?? '')}: {String(report.nodes)} nodes, {String(report.relationships)} relationships,
          counters {JSON.stringify(report.counters)}{report.file_changes ? `, file changes ${JSON.stringify(Object.fromEntries(Object.entries(report.file_changes as Record<string, unknown[]>).map(([k, v]) => [k, v.length])))}` : ''}</div>
      )}
    </section>
  )
}

function ModesPanel() {
  const { activeId, toast } = useApp()
  const [mode, setMode] = useState(MODES[2][0])
  const [params, setParams] = useState<Record<string, string>>({ depth: '3' })
  const [result, setResult] = useState<NeoResult | null>(null)
  const [busy, setBusy] = useState(false)
  const def = MODES.find((m) => m[0] === mode)!
  const run = async () => {
    setBusy(true)
    try { setResult(await neo.template(mode, activeId!, Object.fromEntries(def[2].map((k) => [k, params[k] ?? ''])))) }
    catch (e) { toast((e as Error).message, 'error'); setResult(null) } finally { setBusy(false) }
  }
  const graph = useMemo(() => (result ? neoToGraph(result.graph) : null), [result])
  return (
    <section className="panel stack-sm">
      <h3>Knowledge graph views</h3>
      <form className="row wrap" onSubmit={(e) => { e.preventDefault(); run() }}>
        <select value={mode} onChange={(e) => { setMode(e.target.value); setResult(null) }} aria-label="Graph mode">{MODES.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
        {def[2].map((k) => k === 'depth'
          ? <label key={k} className="small">Depth<select value={params.depth} onChange={(e) => setParams({ ...params, depth: e.target.value })}>{[1, 2, 3, 4].map((d) => <option key={d}>{d}</option>)}</select></label>
          : <input key={k} placeholder={k === 'name' ? 'file path, full name or route' : k} value={params[k] ?? ''} onChange={(e) => setParams({ ...params, [k]: e.target.value })} aria-label={k} />)}
        <button className="primary" type="submit" disabled={busy}>{busy ? <Loader2 size={14} className="spin" /> : <Play size={14} />} Show</button>
      </form>
      {result && <details><summary className="small muted">Cypher ({result.count} rows, {result.duration_ms} ms)</summary><pre className="raw small">{result.cypher}</pre></details>}
      {graph && graph.nodes.length > 0 ? (<><GraphCanvas nodes={graph.nodes} edges={graph.edges} height={540} exportName={`kg-${mode}`} />
        <Legend types={[...new Set(graph.nodes.map((n) => n.type))]} /></>)
        : result && (result.rows.length ? (
          <div className="table-wrap"><table><thead><tr>{result.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{result.rows.map((r, i) => <tr key={i}>{result.columns.map((c) => <td key={c} className="small mono">{JSON.stringify(r[c])}</td>)}</tr>)}</tbody></table></div>
        ) : <Empty title="No results">Sync the project first, or try another view.</Empty>)}
    </section>
  )
}

function Body() {
  const [status, setStatus] = useState<NeoStatus | null>(null)
  useEffect(() => { neo.status().then(setStatus, () => {}) }, [])
  if (!status) return <p className="muted"><Loader2 size={14} className="spin" /> Checking Neo4j…</p>
  if (!status.connected) return <Empty title="Neo4j is not connected">{status.error?.message ?? status.diagnostics.join(' ')} Set it up in Neo4j → Connection.</Empty>
  return <div className="stack"><SyncPanel status={status} /><ModesPanel /></div>
}

export default function GraphSync() {
  return (
    <>
      <PageHeader title="Knowledge graph" subtitle="Import the active project into Neo4j and explore it through evidence-backed graph views." />
      <RequireAnalysis><Body /></RequireAnalysis>
    </>
  )
}

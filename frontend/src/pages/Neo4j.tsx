import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, Database, History, Loader2, Play, PlugZap, RefreshCw, Save, Search, ShieldCheck, Trash2, XCircle } from 'lucide-react'
import { neo, type NeoCompat, type NeoResult, type NeoSchema, type NeoStatus } from '../apiGraph'
import GraphCanvas, { Legend } from '../components/GraphCanvas'
import { Badge, Empty, PageHeader, Pager, Stat, usePaged } from '../components/ui'
import { neoToGraph, nodeTitle } from '../lib/neo'
import { useApp } from '../state'

/** Shown on every Neo4j page when there is no usable connection; the rest of RepoLens keeps working. */
function useNeoStatus() {
  const [status, setStatus] = useState<NeoStatus | null>(null)
  useEffect(() => { neo.status().then(setStatus, () => setStatus(null)) }, [])
  return [status, setStatus] as const
}

function NotConnected({ status }: { status: NeoStatus | null }) {
  if (!status) return <p className="muted"><Loader2 size={14} className="spin" /> Checking Neo4j…</p>
  return (
    <Empty title={status.configured ? 'Neo4j is not reachable' : 'Neo4j is not configured'}>
      {status.error?.message ?? status.diagnostics.join(' ')} Configure it in <a href="/neo4j">Neo4j → Connection</a>. The rest of RepoLens keeps working.
    </Empty>
  )
}

// ---- Connection ------------------------------------------------------------------------------------

export function Neo4jConnection() {
  const { toast } = useApp()
  const [status, setStatus] = useNeoStatus()
  const [form, setForm] = useState({ uri: '', username: '', database: '', auth_mode: 'basic' })
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (status) setForm({ uri: status.uri, username: status.username ?? '', database: status.database === '(server default)' ? '' : status.database, auth_mode: status.auth_mode })
  }, [status?.uri])

  const run = async (fn: () => Promise<NeoStatus>, done: string) => {
    setBusy(true)
    try { const s = await fn(); setStatus(s); toast(s.connected ? done : (s.error?.message ?? 'Not connected'), s.connected ? 'ok' : 'error') }
    catch (e) { toast((e as Error).message, 'error') } finally { setBusy(false) }
  }
  const save = (e: React.FormEvent) => {
    e.preventDefault()
    run(() => neo.config({ ...form, ...(password ? { password } : {}) }), 'Connected to Neo4j.')
    setPassword('')
  }
  const toggleWrites = () => {
    if (!status) return
    if (!status.allow_writes && !confirm('Allow RepoLens to write its own namespaced nodes to this database?\n\nEvery import still shows a dry-run plan and needs explicit confirmation. RepoLens never edits or deletes nodes it did not create.')) return
    run(() => neo.config({ allow_writes: !status.allow_writes }), status.allow_writes ? 'Writes disabled.' : 'Writes enabled (with per-import confirmation).')
  }

  return (
    <div className="stack narrow">
      <PageHeader title="Neo4j connection" subtitle="Read-only by default. Credentials stay on the backend and are never shown here." />
      {status && (
        <section className="panel stack-sm">
          <h3>{status.connected ? <CheckCircle2 size={16} className="ok-text" /> : <XCircle size={16} className="error-text" />}
            {status.connected ? `Connected — Neo4j ${status.version} (${status.edition})` : 'Not connected'}</h3>
          <div className="kv">
            <span>URI</span><span className="mono">{status.uri || '—'}</span>
            <span>Auth</span><span>{status.auth_mode === 'none' ? 'none' : `basic as ${status.username || 'neo4j'} · password ${status.password_configured ? 'configured' : 'not set'}`}</span>
            <span>Database</span><span>{status.active_database ?? status.database}</span>
            <span>Latency</span><span>{status.latency_ms != null ? `${status.latency_ms} ms` : '—'}</span>
            <span>Writes</span><span>{status.allow_writes ? <span className="warn-text">allowed (each import needs confirmation)</span> : 'disabled (read-only)'}</span>
          </div>
          {status.databases.length > 0 && (
            <table><thead><tr><th>Database</th><th>Status</th><th>Default</th><th>Message</th></tr></thead>
              <tbody>{status.databases.map((d) => (
                <tr key={d.name}><td className="mono">{d.name}</td><td className={d.currentStatus === 'online' ? 'ok-text' : 'error-text'}>{d.currentStatus}</td>
                  <td>{d.default ? 'yes' : ''}</td><td className="small break">{d.statusMessage}</td></tr>))}</tbody></table>
          )}
          {status.diagnostics.length > 0 && <div className="alert warn small"><ul className="plain">{status.diagnostics.map((d) => <li key={d}>{d}</li>)}</ul></div>}
          <div className="row wrap">
            <button onClick={() => run(neo.status, 'Connection OK.')} disabled={busy}><PlugZap size={14} /> Test connection</button>
            <button onClick={() => run(neo.reconnect, 'Reconnected.')} disabled={busy}><RefreshCw size={14} /> Reconnect</button>
            <button onClick={toggleWrites} disabled={busy || !status.connected}><ShieldCheck size={14} /> {status.allow_writes ? 'Disable writes' : 'Allow RepoLens writes…'}</button>
          </div>
        </section>
      )}
      <form className="panel stack-sm" onSubmit={save}>
        <h3>Configuration</h3>
        <p className="small muted">Environment variables (NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE, NEO4J_AUTH_MODE) take precedence over these fields.</p>
        <label>URI<input className="mono" value={form.uri} onChange={(e) => setForm({ ...form, uri: e.target.value })} placeholder="bolt://localhost:7687" /></label>
        <div className="row wrap">
          <label>Auth mode<select value={form.auth_mode} onChange={(e) => setForm({ ...form, auth_mode: e.target.value })}><option value="basic">basic</option><option value="none">none</option></select></label>
          <label className="grow">Username<input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} placeholder="neo4j" disabled={form.auth_mode === 'none'} /></label>
          <label className="grow">Database<input value={form.database} onChange={(e) => setForm({ ...form, database: e.target.value })} placeholder="(server default)" /></label>
        </div>
        <label>Password (kept in backend memory only)<input type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)}
          placeholder={status?.password_configured ? '•••••••• (configured)' : ''} disabled={form.auth_mode === 'none'} /></label>
        <div className="row end"><button className="primary" type="submit" disabled={busy}>{busy ? <Loader2 size={14} className="spin" /> : <Save size={14} />} Save & connect</button></div>
      </form>
    </div>
  )
}

// ---- Schema explorer + compatibility --------------------------------------------------------------

export function Neo4jSchema() {
  const [status] = useNeoStatus()
  const [schema, setSchema] = useState<NeoSchema | null>(null)
  const [compat, setCompat] = useState<NeoCompat | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!status?.connected) return
    neo.schema().then(setSchema, (e: Error) => setError(e.message))
    neo.compat().then(setCompat, (e: Error) => setError(e.message))
  }, [status?.connected])
  if (!status?.connected) return <><PageHeader title="Schema explorer" /><NotConnected status={status} /></>
  return (
    <div className="stack">
      <PageHeader title="Schema explorer" subtitle="Labels, relationship types, properties, constraints and indexes, plus how they map to RepoLens concepts." />
      {error && <div className="alert error">{error}</div>}
      {schema && (
        <div className="cards">
          <Stat label="Nodes" value={schema.totals.nodes} /><Stat label="Relationships" value={schema.totals.relationships} />
          <Stat label="Labels" value={schema.labels.length} /><Stat label="Relationship types" value={schema.relationship_types.length} />
          <Stat label="Property keys" value={schema.property_keys.length} /><Stat label="Constraints / indexes" value={`${schema.constraints.length} / ${schema.indexes.length}`} />
        </div>
      )}
      {compat && (
        <>
          <div className="alert info small">Schema registry v{compat.registry_version}: {compat.summary.mapped_labels} labels mapped to RepoLens concepts,
            {' '}{compat.summary.unknown_labels.length} preserved as-is{compat.summary.labels_with_duplicates.length ? `, duplicate candidates in ${compat.summary.labels_with_duplicates.join(', ')}` : ''}.
            Nothing is renamed or modified.</div>
          <div className="grid-2">
            <section className="panel"><h3>Node labels</h3><div className="table-wrap"><table>
              <thead><tr><th>Label</th><th>Count</th><th>RepoLens concept</th><th>Identity key</th><th>Duplicates</th></tr></thead>
              <tbody>{compat.labels.map((l) => (
                <tr key={l.label}><td className="mono">{l.label}</td><td>{l.count.toLocaleString()}</td>
                  <td>{l.concept ?? <span className="muted">{l.status}</span>}</td><td className="mono small">{l.identity_key ?? <span className="warn-text">missing</span>}</td>
                  <td className="small">{l.duplicate_candidates.map((d) => `${d.key} ×${d.count}`).join('; ')}</td></tr>))}</tbody></table></div></section>
            <section className="panel"><h3>Relationship types</h3><div className="table-wrap"><table>
              <thead><tr><th>Type</th><th>Count</th><th>Concept</th><th>Observed patterns</th></tr></thead>
              <tbody>{compat.relationship_types.map((r) => (
                <tr key={r.type}><td className="mono">{r.type}</td><td>{r.count.toLocaleString()}</td><td>{r.concept ?? <span className="muted">preserved</span>}</td>
                  <td className="small mono">{r.observed_patterns.map((p) => `(${p.from_labels.join(':')})→(${p.to_labels.join(':')}) ×${p.c}`).join('; ')}</td></tr>))}</tbody></table></div></section>
          </div>
        </>
      )}
      {schema && (
        <div className="grid-2">
          <section className="panel"><h3>Constraints</h3><ul className="plain small mono">{schema.constraints.map((c, i) => <li key={i}>{String(c.name)} · {String(c.type)} · {JSON.stringify(c.labelsOrTypes)} {JSON.stringify(c.properties)}</li>)}{!schema.constraints.length && <li className="muted">None</li>}</ul></section>
          <section className="panel"><h3>Indexes</h3><ul className="plain small mono">{schema.indexes.map((c, i) => <li key={i}>{String(c.name)} · {String(c.type)} · {JSON.stringify(c.labelsOrTypes)} {JSON.stringify(c.properties)} · {String(c.state)}</li>)}</ul></section>
          <section className="panel"><h3>Property keys</h3><div className="chips">{schema.property_keys.map((k) => <span className="chip" key={k}>{k}</span>)}</div></section>
        </div>
      )}
    </div>
  )
}

// ---- Graph browser ----------------------------------------------------------------------------------

export function Neo4jBrowser() {
  const { projects, toast } = useApp()
  const [status] = useNeoStatus()
  const [labels, setLabels] = useState<string[]>([])
  const [q, setQ] = useState(''), [label, setLabel] = useState(''), [project, setProject] = useState(''), [limit, setLimit] = useState(50)
  const [depth, setDepth] = useState(1), [direction, setDirection] = useState('both')
  const [result, setResult] = useState<NeoResult | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [detail, setDetail] = useState<Awaited<ReturnType<typeof neo.node>> | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (status?.connected) neo.schema().then((s) => setLabels(s.labels.map((l) => l.label)), () => {}) }, [status?.connected])
  useEffect(() => { setDetail(null); if (selected) neo.node(selected).then(setDetail, (e: Error) => toast(e.message, 'error')) }, [selected])

  const go = async (fn: () => Promise<NeoResult>, merge = false) => {
    setBusy(true)
    try {
      const r = await fn()
      setResult((old) => (merge && old ? { ...r, graph: {
        nodes: [...new Map([...old.graph.nodes, ...r.graph.nodes].map((n) => [n.id, n])).values()],
        relationships: [...new Map([...old.graph.relationships, ...r.graph.relationships].map((x) => [x.id, x])).values()] } } : r))
    } catch (e) { toast((e as Error).message, 'error') } finally { setBusy(false) }
  }
  const graph = useMemo(() => (result ? neoToGraph(result.graph) : null), [result])
  if (!status?.connected) return <><PageHeader title="Graph browser" /><NotConnected status={status} /></>

  return (
    <div className="stack">
      <PageHeader title="Graph browser" subtitle="Search, expand and inspect nodes. Read-only." />
      <form className="panel row wrap" onSubmit={(e) => { e.preventDefault(); go(() => neo.search(q, label, project, limit)) }}>
        <input className="grow" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, full name, route or file path…" aria-label="Search text" />
        <select value={label} onChange={(e) => setLabel(e.target.value)} aria-label="Label"><option value="">Any label</option>{labels.map((l) => <option key={l}>{l}</option>)}</select>
        <select value={project} onChange={(e) => setProject(e.target.value)} aria-label="Project"><option value="">Any project</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <select value={limit} onChange={(e) => setLimit(+e.target.value)} aria-label="Limit">{[25, 50, 100, 250].map((n) => <option key={n} value={n}>{n} results</option>)}</select>
        <button className="primary" type="submit" disabled={busy}>{busy ? <Loader2 size={14} className="spin" /> : <Search size={14} />} Search</button>
      </form>
      <div className="split">
        <section className="panel">
          {graph ? (<>
            <div className="panel-head"><span className="muted small">{graph.nodes.length} nodes · {graph.edges.length} relationships{result?.truncated ? ' · result limit reached' : ''}</span>
              <button className="sm" onClick={() => { setResult(null); setSelected(null) }}>Clear</button></div>
            <GraphCanvas nodes={graph.nodes} edges={graph.edges} selected={selected} onSelectNode={setSelected} height={520} exportName="neo4j-graph" />
            <Legend types={[...new Set(graph.nodes.map((n) => n.type))]} />
          </>) : <Empty title="Search the graph to start browsing" />}
        </section>
        <section className="panel detail-panel">
          {!detail ? <p className="muted small">Select a node to inspect its properties and relationships.</p> : (
            <div className="stack-sm">
              <div className="eyebrow">{detail.node.labels.join(' : ')}</div>
              <h3 className="break">{nodeTitle(detail.node.properties, detail.node.labels)}</h3>
              <div className="row wrap">
                <label className="small">Depth<select value={depth} onChange={(e) => setDepth(+e.target.value)}>{[1, 2, 3].map((d) => <option key={d}>{d}</option>)}</select></label>
                <label className="small">Direction<select value={direction} onChange={(e) => setDirection(e.target.value)}><option value="both">both</option><option value="out">outgoing</option><option value="in">incoming</option></select></label>
                <button className="sm primary" onClick={() => go(() => neo.expand(selected!, depth, direction, '', 100), true)}>Expand</button>
              </div>
              <h4>Outgoing</h4><ul className="plain small">{detail.outgoing.map((r) => <li key={r.type}><button className="link mono" onClick={() => go(() => neo.expand(selected!, 1, 'out', r.type, 100), true)}>{r.type}</button> ×{r.count}</li>)}{!detail.outgoing.length && <li className="muted">None</li>}</ul>
              <h4>Incoming</h4><ul className="plain small">{detail.incoming.map((r) => <li key={r.type}><button className="link mono" onClick={() => go(() => neo.expand(selected!, 1, 'in', r.type, 100), true)}>{r.type}</button> ×{r.count}</li>)}{!detail.incoming.length && <li className="muted">None</li>}</ul>
              <h4>Properties</h4>
              <table className="small"><tbody>{Object.entries(detail.node.properties).map(([k, v]) => <tr key={k}><td className="mono muted">{k}</td><td className="mono break">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</td></tr>)}</tbody></table>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

// ---- Cypher workspace -------------------------------------------------------------------------------

const EXAMPLE = 'MATCH (n)\nRETURN labels(n) AS labels, count(*) AS nodes\nORDER BY nodes DESC\nLIMIT 25'

export function Neo4jCypher() {
  const { toast } = useApp()
  const [status] = useNeoStatus()
  const [cypher, setCypher] = useState(EXAMPLE)
  const [limit, setLimit] = useState(200), [timeout, setTimeoutS] = useState(15)
  const [result, setResult] = useState<NeoResult | null>(null)
  const [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const [view, setView] = useState<'table' | 'graph'>('table')
  const [saved, setSaved] = useState<{ name: string; cypher: string }[]>([])
  const [history, setHistory] = useState<Awaited<ReturnType<typeof neo.history>>>([])
  const refresh = () => { neo.saved().then(setSaved, () => {}); neo.history().then(setHistory, () => {}) }
  useEffect(refresh, [])
  const page = usePaged(result?.rows ?? [], 50)
  const graph = useMemo(() => (result ? neoToGraph(result.graph) : null), [result])

  const run = async () => {
    setBusy(true); setError('')
    try { const r = await neo.query(cypher, limit, timeout); setResult(r); if (!r.rows.length && r.graph.nodes.length) setView('graph') }
    catch (e) { setError((e as Error).message); setResult(null) } finally { setBusy(false); refresh() }
  }
  const save = async () => {
    const name = prompt('Name for this query:')
    if (name) { setSaved(await neo.save(name, cypher)); toast('Query saved.', 'ok') }
  }
  if (!status?.connected) return <><PageHeader title="Cypher workspace" /><NotConnected status={status} /></>

  return (
    <div className="stack">
      <PageHeader title="Cypher workspace" subtitle="Read-only: the server classifies each statement and runs it in a read transaction with a timeout and result limit." />
      <div className="studio">
        <aside className="panel doc-list">
          <div className="eyebrow">Saved queries</div>
          {saved.map((s) => (
            <div key={s.name} className="row"><button className="doc-item grow" onClick={() => setCypher(s.cypher)}><Database size={13} /> <span className="ellipsis">{s.name}</span></button>
              <button className="icon" aria-label={`Delete ${s.name}`} onClick={async () => setSaved(await neo.unsave(s.name))}><Trash2 size={13} /></button></div>
          ))}
          {!saved.length && <p className="muted small">None yet.</p>}
          <div className="eyebrow"><History size={12} /> History</div>
          {history.slice(0, 15).map((h, i) => (
            <button key={i} className="doc-item" title={h.cypher} onClick={() => setCypher(h.cypher)}>
              <span className={h.ok ? 'ok-text' : 'error-text'}>●</span> <span className="ellipsis">{h.cypher.replace(/\s+/g, ' ')}</span>
            </button>
          ))}
        </aside>
        <section className="panel stack-sm">
          <textarea className="editor cypher" rows={8} value={cypher} onChange={(e) => setCypher(e.target.value)} spellCheck={false} aria-label="Cypher query"
            onKeyDown={(e) => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); run() } }} />
          <div className="row wrap">
            <button className="primary" onClick={run} disabled={busy} title="Ctrl+Enter">{busy ? <Loader2 size={14} className="spin" /> : <Play size={14} />} Run (read-only)</button>
            <button onClick={save}><Save size={14} /> Save</button>
            <label className="small">Limit<input type="number" min={1} max={2000} value={limit} onChange={(e) => setLimit(+e.target.value)} style={{ width: 90 }} /></label>
            <label className="small">Timeout (s)<input type="number" min={1} max={60} value={timeout} onChange={(e) => setTimeoutS(+e.target.value)} style={{ width: 70 }} /></label>
            {result && <span className="small muted">{result.count} row(s){result.truncated ? ' (limit reached)' : ''} · {result.duration_ms} ms</span>}
          </div>
          {error && <div className="alert error">{error}</div>}
          {result && (<>
            <div className="segmented"><button className={view === 'table' ? 'active' : ''} onClick={() => setView('table')}>Table</button>
              <button className={view === 'graph' ? 'active' : ''} onClick={() => setView('graph')} disabled={!graph?.nodes.length}>Graph</button></div>
            {view === 'table' ? (<>
              <div className="table-wrap tall"><table><thead><tr>{result.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                <tbody>{page.rows.map((r, i) => <tr key={i}>{result.columns.map((c) => <td key={c} className="mono small break">{fmt(r[c])}</td>)}</tr>)}</tbody></table></div>
              <Pager p={page} />
            </>) : graph && <GraphCanvas nodes={graph.nodes} edges={graph.edges} height={480} exportName="cypher-result" />}
          </>)}
          <p className="small muted"><Badge value="confirmed" title="server-side" /> Writes, schema changes and administration commands are rejected by the server-side check and the read transaction.</p>
        </section>
      </div>
    </div>
  )
}

function fmt(v: unknown): string {
  if (v && typeof v === 'object' && '_kind' in (v as Record<string, unknown>)) {
    const o = v as { _kind: string; labels?: string[]; type?: string; properties?: Record<string, unknown> }
    if (o._kind === 'node') return `(${(o.labels ?? []).join(':')} ${nodeTitle(o.properties ?? {})})`
    if (o._kind === 'relationship') return `[:${o.type}]`
    if (o._kind === 'path') return '(path)'
  }
  return typeof v === 'object' ? JSON.stringify(v) : String(v ?? '')
}

import { useEffect, useMemo, useState } from 'react'
import { Check, Download, GitCompare, Loader2, Plus, RefreshCw, Trash2, X } from 'lucide-react'
import { mig, type MappingRow, type MigrationDetail, type MigrationSummary, type ParityFinding } from '../apiGraph'
import GraphCanvas from '../components/GraphCanvas'
import { Empty, PageHeader, Pager, Stat, usePaged } from '../components/ui'
import type { GEdge, GNode } from '../lib/graph'
import { useApp } from '../state'

const STATUS_CLASS: Record<string, string> = { VERIFIED: 'ok-text', IMPLEMENTED: 'ok-text', MAPPED: 'ok-text', CANDIDATE: 'warn-text', REVIEW_REQUIRED: 'warn-text', NOT_MIGRATING: 'muted' }

function Create({ onCreated }: { onCreated: (id: string) => void }) {
  const { projects, toast } = useApp()
  const analysed = projects.filter((p) => p.analysis_id)
  const [form, setForm] = useState({ name: '', legacy_project: '', target_project: '', source_tech: '', target_tech: '' })
  const [busy, setBusy] = useState(false)
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true)
    try { const m = await mig.create(form); toast('Migration project created; candidates generated.', 'ok'); onCreated(m.id) }
    catch (err) { toast((err as Error).message, 'error') } finally { setBusy(false) }
  }
  return (
    <form className="panel stack-sm" onSubmit={submit}>
      <h3><Plus size={15} /> New migration project</h3>
      {analysed.length < 2 && <div className="alert warn small">Analyze at least two repositories (legacy and target) first.</div>}
      <div className="row wrap">
        <input className="grow" placeholder="Name (optional)" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} aria-label="Migration name" />
        <select value={form.legacy_project} onChange={(e) => setForm({ ...form, legacy_project: e.target.value })} aria-label="Legacy repository" required>
          <option value="">Legacy repository…</option>{analysed.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <select value={form.target_project} onChange={(e) => setForm({ ...form, target_project: e.target.value })} aria-label="Target repository" required>
          <option value="">Target repository…</option>{analysed.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <input placeholder="Source technology" value={form.source_tech} onChange={(e) => setForm({ ...form, source_tech: e.target.value })} aria-label="Source technology" />
        <input placeholder="Target technology" value={form.target_tech} onChange={(e) => setForm({ ...form, target_tech: e.target.value })} aria-label="Target technology" />
        <button className="primary" type="submit" disabled={busy || !form.legacy_project || !form.target_project}>{busy ? <Loader2 size={14} className="spin" /> : <GitCompare size={14} />} Create & compare</button>
      </div>
    </form>
  )
}

function MappingActions({ row, d, onDone }: { row: MappingRow; d: MigrationDetail; onDone: (d: MigrationDetail) => void }) {
  const { toast } = useApp()
  const [target, setTarget] = useState('')
  const act = async (body: Record<string, unknown>) => {
    try { onDone(await mig.act(d.migration.id, { legacy: row.legacy, ...body })) } catch (e) { toast((e as Error).message, 'error') }
  }
  const setStatus = (status: string) => {
    let note = ''
    if (status === 'VERIFIED' || status === 'NOT_MIGRATING') {
      note = prompt(status === 'VERIFIED' ? 'How was parity verified? (required)' : 'Why is this not migrating?') ?? ''
      if (!note.trim()) return
    }
    act({ action: 'status', status, note })
  }
  const choices = d.target_choices.filter((c) => c.kind === row.kind)
  return (
    <div className="row wrap">
      {row.status === 'CANDIDATE' && <><button className="sm" onClick={() => act({ action: 'accept' })} title="Accept candidate"><Check size={13} /></button>
        <button className="sm" onClick={() => act({ action: 'reject' })} title="Reject candidate"><X size={13} /></button></>}
      <select className="sm" value="" onChange={(e) => e.target.value && setStatus(e.target.value)} aria-label="Set status">
        <option value="">Status…</option>{['MAPPED', 'IMPLEMENTED', 'VERIFIED', 'REVIEW_REQUIRED', 'NOT_MIGRATING'].map((s) => <option key={s}>{s}</option>)}</select>
      <input className="sm" list={`t-${row.kind}`} placeholder="map to…" value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Manual target" style={{ width: 150 }} />
      <datalist id={`t-${row.kind}`}>{choices.slice(0, 500).map((c) => <option key={c.key} value={c.key}>{c.name}</option>)}</datalist>
      {target && <button className="sm primary" onClick={() => { act({ action: 'map', target }); setTarget('') }}>Map</button>}
    </div>
  )
}

function Detail({ id }: { id: string }) {
  const { toast } = useApp()
  const [d, setD] = useState<MigrationDetail | null>(null)
  const [reports, setReports] = useState<Record<string, string>>({})
  const [parity, setParity] = useState<{ summary: Record<string, number>; findings: ParityFinding[] } | null>(null)
  const [tab, setTab] = useState<'mappings' | 'graph' | 'parity' | 'gaps' | 'reports'>('mappings')
  const [kind, setKind] = useState(''), [status, setStatus] = useState(''), [q, setQ] = useState('')
  useEffect(() => { setD(null); mig.get(id).then(setD, (e: Error) => toast(e.message, 'error')); mig.meta().then((m) => setReports(m.reports)) }, [id])
  useEffect(() => { if (tab === 'parity') mig.parity(id).then(setParity, (e: Error) => toast(e.message, 'error')) }, [tab, id, d])
  const rows = useMemo(() => (d?.mappings ?? []).filter((r) => (!kind || r.kind === kind) && (!status || r.status === status) &&
    (!q || `${r.legacy} ${r.target ?? ''}`.toLowerCase().includes(q.toLowerCase()))), [d, kind, status, q])
  const page = usePaged(rows, 40)
  const graph = useMemo(() => {
    if (!d) return null
    const nodes: GNode[] = [], edges: GEdge[] = [], seen = new Set<string>()
    for (const r of rows.filter((x) => x.target).slice(0, 80)) {
      const l = `L:${r.legacy}`, t = `T:${r.target}`
      if (!seen.has(l)) { seen.add(l); nodes.push({ id: l, label: String(r.legacy_entity?.name ?? r.legacy), type: 'target', sub: `legacy · ${r.kind}` }) }
      if (!seen.has(t)) { seen.add(t); nodes.push({ id: t, label: String(r.target_entity?.name ?? r.target), type: 'endpoint', sub: `target · ${r.kind}` }) }
      edges.push({ id: `${l}->${t}`, source: l, target: t, type: 'MIGRATES_TO', label: r.status,
        confidence: ['MAPPED', 'IMPLEMENTED', 'VERIFIED'].includes(r.status) ? 'confirmed' : 'inferred' })
    }
    return { nodes, edges }
  }, [d, rows])
  if (!d) return <p className="muted"><Loader2 size={14} className="spin" /> Loading…</p>
  const t = d.coverage.totals
  return (
    <div className="stack">
      <div className="panel-head"><h2>{d.migration.name}</h2>
        <div className="row"><span className="small muted">{d.migration.legacy_name} ({d.migration.source_tech || '?'}) → {d.migration.target_name} ({d.migration.target_tech || '?'})</span>
          <button className="sm" onClick={async () => setD(await mig.analyze(id))}><RefreshCw size={13} /> Re-compare</button></div></div>
      <div className="cards">
        <Stat label="Legacy entities" value={t.legacy_entities} /><Stat label="Mapped" value={t.mapped} sub={`${t.mapped_pct}% incl. not migrating`} />
        <Stat label="Candidates to review" value={t.candidates} /><Stat label="Unmapped" value={t.unmapped} />
        <Stat label="Implemented / verified" value={`${t.implemented} / ${t.verified}`} /><Stat label="Readiness" value={`${t.readiness_pct}%`} sub="verified + not migrating" />
      </div>
      <div className="alert info small">Candidates come from name, route/contract and dependency similarity. Similarity is not functional equivalence: only an engineer can set VERIFIED, with a note.</div>
      <nav className="subtabs">{(['mappings', 'graph', 'parity', 'gaps', 'reports'] as const).map((x) => <button key={x} className={tab === x ? 'active' : ''} onClick={() => setTab(x)}>{x}</button>)}</nav>
      {tab === 'mappings' && (
        <section className="panel">
          <div className="row wrap">
            <input className="grow" placeholder="Filter…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter mappings" />
            <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Kind"><option value="">All kinds</option>{Object.keys(d.coverage.by_kind).map((k) => <option key={k}>{k}</option>)}</select>
            <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status"><option value="">All statuses</option>{['ANALYZED', 'CANDIDATE', 'MAPPED', 'IMPLEMENTED', 'VERIFIED', 'REVIEW_REQUIRED', 'NOT_MIGRATING'].map((s) => <option key={s}>{s}</option>)}</select>
          </div>
          <div className="table-wrap tall"><table>
            <thead><tr><th>Kind</th><th>Legacy</th><th>Target</th><th>Status</th><th>Score / why</th><th>Actions</th></tr></thead>
            <tbody>{page.rows.map((r) => (
              <tr key={r.legacy}><td>{r.kind}</td><td className="mono small break">{r.legacy}</td><td className="mono small break">{r.target ?? '—'}</td>
                <td className={`small ${STATUS_CLASS[r.status] ?? ''}`}>{r.status}{r.notes && <div className="tiny muted">{r.notes}</div>}</td>
                <td className="small" title={r.reasons.join('\n')}>{r.score}<div className="tiny muted">{r.reasons.slice(0, 2).join('; ')}</div></td>
                <td><MappingActions row={r} d={d} onDone={setD} /></td></tr>))}</tbody></table></div>
          <Pager p={page} />
        </section>
      )}
      {tab === 'graph' && graph && (graph.nodes.length
        ? <section className="panel"><h3>Legacy → migration mappings → target</h3><GraphCanvas nodes={graph.nodes} edges={graph.edges} height={560} exportName="migration-mapping" /></section>
        : <Empty title="No mappings to draw for the current filters" />)}
      {tab === 'parity' && (parity ? (
        <section className="panel">
          <div className="chips">{Object.entries(parity.summary).map(([k, v]) => <span key={k} className="chip">{k} {v}</span>)}</div>
          <div className="table-wrap tall"><table><thead><tr><th>Category</th><th>Legacy</th><th>Target</th><th>Differences / evidence</th></tr></thead>
            <tbody>{parity.findings.map((f, i) => (
              <tr key={i}><td className={f.category === 'MATCHED' ? 'ok-text small' : 'warn-text small'}>{f.category}</td>
                <td className="mono small">{String(f.legacy?.name ?? '—')}</td><td className="mono small">{String(f.target?.name ?? '—')}</td>
                <td className="small">{f.checks.filter((c) => c.result !== 'match').map((c) => `${c.aspect}: ${String(c.legacy ?? '—')} vs ${String(c.target ?? '—')} (${c.result})`).join('; ')}
                  <div className="tiny muted mono">{f.evidence.join(' · ')}</div></td></tr>))}</tbody></table></div>
          <p className="small muted">MATCHED means the static evidence agrees (route, method, declared types, auth, data stores, tests); it is not proof of identical behaviour.</p>
        </section>) : <p className="muted"><Loader2 size={14} className="spin" /> Comparing…</p>)}
      {tab === 'gaps' && (
        <div className="grid-2">
          <section className="panel"><h3>Target-only components ({d.target_only.length})</h3><ul className="plain small mono file-list">{d.target_only.map((x) => <li key={String(x.key)}>{String(x.key)}</li>)}</ul></section>
          <section className="panel"><h3>Unresolved dependencies ({d.unresolved_dependencies.length})</h3><ul className="plain small">{d.unresolved_dependencies.map((u, i) => <li key={i}><span className="mono">{u.module}</span> depends on unmapped <span className="mono">{u.depends_on}</span></li>)}{!d.unresolved_dependencies.length && <li className="muted">None</li>}</ul></section>
        </div>
      )}
      {tab === 'reports' && (
        <section className="panel"><ul className="plain">{Object.entries(reports).map(([k, title]) => (
          <li key={k} className="row"><span className="grow">{title}</span>
            <a className="button sm" href={mig.reportUrl(id, k, 'md')}><Download size={13} /> Markdown</a><a className="button sm" href={mig.reportUrl(id, k, 'csv')}><Download size={13} /> CSV</a></li>))}</ul></section>
      )}
    </div>
  )
}

export default function MigrationStudio() {
  const { toast } = useApp()
  const [list, setList] = useState<MigrationSummary[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const refresh = () => mig.list().then((l) => { setList(l); setSelected((s) => s ?? l[0]?.id ?? null) }, (e: Error) => toast(e.message, 'error'))
  useEffect(() => { refresh() }, [])
  return (
    <div className="stack">
      <PageHeader title="Migration Studio" subtitle="Map a legacy repository onto its replacement, review candidates, verify parity and report coverage." />
      <Create onCreated={(id) => { setSelected(id); refresh() }} />
      {list.length > 0 && (
        <nav className="subtabs">{list.map((m) => (
          <span key={m.id} className="row">
            <button className={m.id === selected ? 'active' : ''} onClick={() => setSelected(m.id)}>{m.name} · {m.summary.mapped_pct}%</button>
            <button className="icon" aria-label={`Delete ${m.name}`} onClick={async () => { if (confirm(`Delete migration "${m.name}"? Repositories are not affected.`)) { await mig.remove(m.id); setSelected(null); refresh() } }}><Trash2 size={13} /></button>
          </span>))}</nav>
      )}
      {selected ? <Detail id={selected} /> : <Empty title="No migration projects yet">Analyze a legacy and a target repository, then create a migration project above.</Empty>}
    </div>
  )
}

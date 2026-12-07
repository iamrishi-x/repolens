import { useMemo, useState } from 'react'
import type { Analysis } from '../api'
import GraphCanvas, { Legend } from '../components/GraphCanvas'
import { PageHeader, RequireAnalysis } from '../components/ui'
import type { GEdge } from '../lib/graph'
import { useApp } from '../state'
import { Inspector, toGraph } from './Architecture'

function DependenciesView({ a }: { a: Analysis }) {
  const { entities, relationships } = a.analysis.graph
  const ins = a.analysis.insights
  const [focus, setFocus] = useState<string | null>(null)
  const [depth, setDepth] = useState(1)
  const [q, setQ] = useState('')
  const [hiddenRels, setHiddenRels] = useState<Set<string>>(new Set(['contains']))
  const [selected, setSelected] = useState<string | null>(null)
  const [edge, setEdge] = useState<GEdge | null>(null)
  const relTypes = [...new Set(relationships.map((r) => r.type))]

  const graph = useMemo(() => {
    const keepRels = new Set(relTypes.filter((t) => !hiddenRels.has(t)))
    if (!focus) {  // overview: module-level dependencies and data stores
      return toGraph(entities, relationships, new Set(['module', 'database']), keepRels)
    }
    const rels = relationships.filter((r) => keepRels.has(r.type))
    const keep = new Set([focus])
    let frontier = new Set([focus])
    for (let d = 0; d < depth; d++) {
      const next = new Set<string>()
      for (const r of rels) {
        if (frontier.has(r.source) && !keep.has(r.target)) next.add(r.target)
        if (frontier.has(r.target) && !keep.has(r.source)) next.add(r.source)
      }
      next.forEach((n) => keep.add(n))
      frontier = next
    }
    const types = new Set(entities.filter((e) => keep.has(e.id)).map((e) => e.type))
    return toGraph(entities.filter((e) => keep.has(e.id)), rels, types, keepRels)
  }, [entities, relationships, focus, depth, [...hiddenRels].join()])

  const matches = q.trim().length > 1 ? entities.filter((e) => e.name.toLowerCase().includes(q.toLowerCase()) || e.path?.toLowerCase().includes(q.toLowerCase())).slice(0, 20) : []
  const label = (id: string) => entities.find((e) => e.id === id)?.name ?? id

  return (
    <div className="stack">
      <div className="three-pane">
        <aside className="panel pane-left">
          <div className="eyebrow">Focus on a node</div>
          <input className="filter" placeholder="Search files, modules, endpoints…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search graph nodes" />
          <ul className="plain node-list">{matches.map((e) => <li key={e.id}><button className="link" onClick={() => { setFocus(e.id); setSelected(e.id); setQ('') }}>{e.name}</button> <span className="tiny muted">{e.type}</span></li>)}</ul>
          {focus && (<>
            <div className="small">Focused: <strong className="break">{label(focus)}</strong></div>
            <label className="small">Depth <select value={depth} onChange={(e) => setDepth(+e.target.value)}><option value={1}>1 hop</option><option value={2}>2 hops</option><option value={3}>3 hops</option></select></label>
            <button onClick={() => { setFocus(null); setSelected(null) }}>Back to module overview</button>
          </>)}
          <div className="eyebrow">Relationships</div>
          {relTypes.map((t) => (
            <label key={t} className="check"><input type="checkbox" checked={!hiddenRels.has(t)} onChange={() => { const n = new Set(hiddenRels); n.has(t) ? n.delete(t) : n.add(t); setHiddenRels(n) }} /> {t}</label>
          ))}
        </aside>
        <section className="panel pane-center">
          <div className="panel-head"><h3>{focus ? `Neighbourhood of ${label(focus)}` : 'Module dependencies'}</h3><span className="muted small">{graph.nodes.length} nodes · {graph.edges.length} edges</span></div>
          <GraphCanvas nodes={graph.nodes} edges={graph.edges} selected={selected} selectedEdge={edge?.id} height="calc(100vh - 330px)"
            onSelectNode={(id) => { setSelected(id); setEdge(null) }} onSelectEdge={setEdge} exportName={`${a.name}-dependencies`} />
          <Legend types={[...new Set(graph.nodes.map((n) => n.type))]} />
          {selected && selected !== focus && <button className="sm" onClick={() => setFocus(selected)}>Focus on selected node</button>}
        </section>
        <aside className="panel pane-right"><Inspector a={a} selected={selected} edge={edge} onSelect={setSelected} /></aside>
      </div>

      <div className="grid-2">
        <section className="panel">
          <h3>Dependency cycles</h3>
          <p className="small muted">Strongly connected components of confirmed production imports.</p>
          <h4>Modules</h4>
          <ul className="plain small mono">{ins.module_cycles.map((c, i) => <li key={i}>{c.join(' ↔ ')}</li>)}{!ins.module_cycles.length && <li className="muted">No module cycles.</li>}</ul>
          <h4>Files</h4>
          <ul className="plain small mono">{ins.file_cycles.map((c, i) => <li key={i}>{c.slice(0, 6).join(' ↔ ')}{c.length > 6 ? ` … (+${c.length - 6})` : ''}</li>)}{!ins.file_cycles.length && <li className="muted">No file cycles.</li>}</ul>
        </section>
        <section className="panel">
          <h3>Orphan candidates</h3>
          <p className="small muted">{ins.orphan_note}</p>
          {ins.orphan_candidates === null ? null : (
            <ul className="plain small mono file-list">{ins.orphan_candidates.map((p) => <li key={p}>{p}</li>)}{!ins.orphan_candidates.length && <li className="muted">None found.</li>}</ul>
          )}
        </section>
      </div>

      <section className="panel">
        <h3>External dependencies <span className="muted small">declared in manifests</span></h3>
        {a.packages.map((p) => (
          <details key={p.path + p.ecosystem}>
            <summary><span className="mono">{p.path}</span> · {p.ecosystem} · {p.dependencies.length} runtime, {p.dev_dependencies.length} dev</summary>
            <div className="chips pad">{p.dependencies.map((d) => <span className="chip" key={d}>{d}</span>)}{p.dev_dependencies.map((d) => <span className="chip dim" key={d}>{d} (dev)</span>)}</div>
          </details>
        ))}
        {!a.packages.length && <p className="muted">No manifests found.</p>}
      </section>
    </div>
  )
}

export default function Dependencies() {
  const { analysis } = useApp()
  return (
    <>
      <PageHeader title="Dependencies" subtitle="Explore imports, calls and data-store usage. Focus on any node to see its neighbourhood." />
      <RequireAnalysis>{analysis && <DependenciesView a={analysis} />}</RequireAnalysis>
    </>
  )
}

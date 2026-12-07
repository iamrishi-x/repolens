import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Copy, Download, Target } from 'lucide-react'
import type { Analysis, Entity, GraphRel } from '../api'
import GraphCanvas, { Legend } from '../components/GraphCanvas'
import Mermaid from '../components/Mermaid'
import { Badge, PageHeader, RequireAnalysis, download } from '../components/ui'
import { TYPE_LABELS, type GEdge, type GNode } from '../lib/graph'
import { useApp } from '../state'

const COMPONENT_TYPES = ['entrypoint', 'controller', 'service', 'repository', 'data_access', 'model', 'api_client', 'database']
const VIEWS = { modules: 'Modules', components: 'Components', files: 'All files' } as const
type View = keyof typeof VIEWS
const MAX_NODES = 350

export function toGraph(entities: Entity[], rels: GraphRel[], keepTypes: Set<string>, keepRels: Set<string>) {
  const ids = new Set(entities.filter((e) => keepTypes.has(e.type)).map((e) => e.id))
  let edges = rels.filter((r) => keepRels.has(r.type) && ids.has(r.source) && ids.has(r.target) && r.source !== r.target)
  let nodes = entities.filter((e) => ids.has(e.id))
  let truncated = 0
  if (nodes.length > MAX_NODES) {  // keep the best-connected nodes so the canvas stays usable
    const degree = new Map<string, number>()
    for (const e of edges) { degree.set(e.source, (degree.get(e.source) ?? 0) + 1); degree.set(e.target, (degree.get(e.target) ?? 0) + 1) }
    truncated = nodes.length - MAX_NODES
    nodes = [...nodes].sort((a, b) => (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0)).slice(0, MAX_NODES)
    const keep = new Set(nodes.map((n) => n.id))
    edges = edges.filter((e) => keep.has(e.source) && keep.has(e.target))
  }
  const gNodes: GNode[] = nodes.map((e) => ({
    id: e.id, type: e.type, label: e.type === 'module' ? e.name : e.name, confidence: e.confidence,
    sub: e.type === 'module' ? `${e.kind ?? ''}` : e.type === 'database' ? 'data store' : e.path?.split('/').slice(0, -1).join('/') || e.module || '',
  }))
  const gEdges: GEdge[] = edges.map((r) => ({
    id: r.id, source: r.source, target: r.target, type: r.type, confidence: r.confidence, evidence: r.evidence,
    label: r.count && r.count > 1 ? `${r.type} ×${r.count}` : r.type === 'imports' ? undefined : r.type,
  }))
  return { nodes: gNodes, edges: gEdges, truncated }
}

export function Inspector({ a, selected, edge, onSelect }: { a: Analysis; selected: string | null; edge: GEdge | null; onSelect: (id: string) => void }) {
  const { entities, relationships } = a.analysis.graph
  const byId = useMemo(() => new Map(entities.map((e) => [e.id, e])), [entities])
  if (edge) {
    return (
      <div className="stack-sm">
        <div className="eyebrow">Relationship</div>
        <h3>{edge.type}</h3>
        <div className="small"><span className="mono">{byId.get(edge.source)?.name}</span> → <span className="mono">{byId.get(edge.target)?.name}</span></div>
        <Badge value={edge.confidence} />
        <h4>Evidence</h4>
        <ul className="plain mono small">{(edge.evidence ?? []).map((e, i) => <li key={i}>{e}</li>)}</ul>
      </div>
    )
  }
  const ent = selected ? byId.get(selected) : null
  if (!ent) return <p className="muted small">Select a node or an edge to see its evidence, incoming and outgoing relationships.</p>
  const incoming = relationships.filter((r) => r.target === ent.id && r.type !== 'contains')
  const outgoing = relationships.filter((r) => r.source === ent.id && r.type !== 'contains')
  const list = (rs: GraphRel[], dir: 'in' | 'out') => rs.slice(0, 40).map((r) => {
    const other = byId.get(dir === 'in' ? r.source : r.target)
    return (
      <li key={r.id}>
        <button className="link" onClick={() => other && onSelect(other.id)}>{other?.name ?? '?'}</button>{' '}
        <span className="muted small">{r.type}{r.count ? ` ×${r.count}` : ''}</span> <Badge value={r.confidence} />
        <div className="mono tiny muted">{r.evidence[0]}</div>
      </li>
    )
  })
  return (
    <div className="stack-sm">
      <div className="eyebrow">{TYPE_LABELS[ent.type] ?? ent.type}</div>
      <h3 className="break">{ent.name}</h3>
      {ent.path && (
        <div className="mono small muted break">
          {ent.path}{ent.line_start && ent.type === 'endpoint' ? `:${ent.line_start}` : ''}
          {ent.type !== 'endpoint' && ent.type !== 'module' && ent.line_start && ent.line_end ? ` · lines ${ent.line_start}–${ent.line_end}` : ''}
        </div>
      )}
      <div><Badge value={ent.confidence} /> <span className="small muted">{ent.evidence.join('; ')}</span></div>
      <div className="row wrap">
        {ent.path && ent.type !== 'module' && <Link className="button sm" to={`/files?path=${encodeURIComponent(ent.path)}`}>Open in files</Link>}
        {(ent.type === 'module' || ent.path) && (
          <Link className="button sm" to={`/impact?type=${ent.type === 'module' ? 'module' : ent.type === 'endpoint' ? 'endpoint' : 'file'}&target=${encodeURIComponent(ent.type === 'module' ? ent.path! : ent.type === 'endpoint' ? ent.id : ent.path!)}`}>
            <Target size={13} /> Impact
          </Link>
        )}
      </div>
      <h4>Incoming ({incoming.length})</h4>
      <ul className="plain">{list(incoming, 'in')}{!incoming.length && <li className="muted small">None</li>}</ul>
      <h4>Outgoing ({outgoing.length})</h4>
      <ul className="plain">{list(outgoing, 'out')}{!outgoing.length && <li className="muted small">None</li>}</ul>
    </div>
  )
}

function ArchitectureView({ a }: { a: Analysis }) {
  const [view, setView] = useState<View>('modules')
  const [tab, setTab] = useState<'graph' | 'mermaid'>('graph')
  const [diagram, setDiagram] = useState<'architecture' | 'layers'>('architecture')
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set(['endpoint', 'file', 'component']))
  const [hiddenRels, setHiddenRels] = useState<Set<string>>(new Set(['contains']))
  const [selected, setSelected] = useState<string | null>(null)
  const [edge, setEdge] = useState<GEdge | null>(null)
  const [q, setQ] = useState('')
  const [svg, setSvg] = useState('')
  const { entities, relationships } = a.analysis.graph

  const viewTypes = view === 'modules' ? ['module', 'database'] : view === 'components' ? [...COMPONENT_TYPES, 'endpoint', 'component'] :
    [...new Set(entities.filter((e) => e.type !== 'module').map((e) => e.type))]
  const keepTypes = new Set(viewTypes.filter((t) => view === 'modules' || !hiddenTypes.has(t)))
  const relTypes = [...new Set(relationships.map((r) => r.type))]
  const keepRels = new Set(relTypes.filter((t) => !hiddenRels.has(t)))
  const graph = useMemo(() => toGraph(entities, relationships, keepTypes, keepRels), [entities, relationships, [...keepTypes].join(), [...keepRels].join()])
  const matches = q.trim() ? graph.nodes.filter((n) => n.label.toLowerCase().includes(q.toLowerCase()) || n.sub?.toLowerCase().includes(q.toLowerCase())).slice(0, 30) : []
  const toggle = (set: Set<string>, setter: (s: Set<string>) => void, t: string) => { const n = new Set(set); n.has(t) ? n.delete(t) : n.add(t); setter(n) }
  const chart = diagram === 'layers' && a.analysis.diagrams.layers ? a.analysis.diagrams.layers : a.analysis.diagrams.architecture

  return (
    <div className="three-pane">
      <aside className="panel pane-left">
        <div className="eyebrow">View</div>
        <div className="segmented" role="tablist">
          {(Object.keys(VIEWS) as View[]).map((v) => (
            <button key={v} role="tab" aria-selected={view === v} className={view === v ? 'active' : ''} onClick={() => { setView(v); setSelected(null); setEdge(null) }}>{VIEWS[v]}</button>
          ))}
        </div>
        <input className="filter" placeholder="Search nodes…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search nodes" />
        {matches.length > 0 && (
          <ul className="plain node-list">{matches.map((n) => <li key={n.id}><button className="link" onClick={() => setSelected(n.id)}>{n.label}</button> <span className="muted tiny">{TYPE_LABELS[n.type]}</span></li>)}</ul>
        )}
        {view !== 'modules' && (<>
          <div className="eyebrow">Entity types</div>
          {viewTypes.map((t) => (
            <label key={t} className="check"><input type="checkbox" checked={!hiddenTypes.has(t)} onChange={() => toggle(hiddenTypes, setHiddenTypes, t)} /> {TYPE_LABELS[t] ?? t}</label>
          ))}
        </>)}
        <div className="eyebrow">Relationships</div>
        {relTypes.map((t) => (
          <label key={t} className="check"><input type="checkbox" checked={!hiddenRels.has(t)} onChange={() => toggle(hiddenRels, setHiddenRels, t)} /> {t}</label>
        ))}
        <div className="eyebrow">Modules</div>
        <ul className="plain node-list">
          {a.analysis.modules.map((m) => (
            <li key={m.id}><button className="link" onClick={() => { setView('modules'); setSelected(`module:${m.path}`) }}>{m.name}</button> <span className="muted tiny">{m.kind}</span></li>
          ))}
        </ul>
      </aside>

      <section className="panel pane-center">
        <div className="panel-head">
          <div className="segmented">
            <button className={tab === 'graph' ? 'active' : ''} onClick={() => setTab('graph')}>Interactive graph</button>
            <button className={tab === 'mermaid' ? 'active' : ''} onClick={() => setTab('mermaid')}>Mermaid</button>
          </div>
          {tab === 'graph' ? <span className="muted small">{graph.nodes.length} nodes · {graph.edges.length} edges{graph.truncated ? ` · ${graph.truncated} low-connectivity nodes hidden` : ''}</span> : (
            <div className="row">
              {a.analysis.diagrams.layers && (
                <select value={diagram} onChange={(e) => setDiagram(e.target.value as 'architecture')} aria-label="Diagram">
                  <option value="architecture">Module architecture</option><option value="layers">Layer diagram</option>
                </select>
              )}
              <button onClick={() => navigator.clipboard.writeText(chart)}><Copy size={14} /> Copy source</button>
              <button onClick={() => download(`${a.name}-${diagram}.svg`, svg, 'image/svg+xml')} disabled={!svg}><Download size={14} /> SVG</button>
              <button onClick={() => download(`${a.name}-${diagram}.mmd`, chart, 'text/plain')}><Download size={14} /> .mmd</button>
            </div>
          )}
        </div>
        {tab === 'graph' ? (<>
          <GraphCanvas nodes={graph.nodes} edges={graph.edges} selected={selected} selectedEdge={edge?.id}
            onSelectNode={(id) => { setSelected(id); setEdge(null) }} onSelectEdge={(e) => { setEdge(e); if (e) setSelected(null) }} height="calc(100vh - 250px)" exportName={`${a.name}-architecture-${view}`} />
          <Legend types={[...new Set(graph.nodes.map((n) => n.type))]} />
        </>) : (<>
          <Mermaid chart={chart} onSvg={setSvg} />
          <pre className="raw small">{chart}</pre>
        </>)}
      </section>

      <aside className="panel pane-right">
        <Inspector a={a} selected={selected} edge={edge} onSelect={(id) => { setSelected(id); setEdge(null) }} />
      </aside>
    </div>
  )
}

export default function Architecture() {
  const { analysis } = useApp()
  return (
    <>
      <PageHeader title="Architecture" subtitle="Evidence-backed graph from static analysis. Solid edges are confirmed; dashed edges are inferred." />
      <RequireAnalysis>{analysis && <ArchitectureView a={analysis} />}</RequireAnalysis>
    </>
  )
}

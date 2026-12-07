import { useMemo, useState, type MouseEvent } from 'react'
import {
  Background, Controls, getNodesBounds, getViewportForBounds, MarkerType, MiniMap, Panel, Position, ReactFlow, useReactFlow,
  type Edge, type Node,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { ImageDown, Loader2 } from 'lucide-react'
import { layoutGraph, NODE_W, TYPE_COLORS, TYPE_LABELS, type GEdge, type GNode } from '../lib/graph'
import { useApp } from '../state'
import { download } from './ui'

/** Renders the whole graph (not just the visible area) to a PNG, as documented by React Flow. */
function ExportPng({ name }: { name: string }) {
  const { getNodes } = useReactFlow()
  const { toast } = useApp()
  const [busy, setBusy] = useState(false)
  const run = async (e: MouseEvent<HTMLButtonElement>) => {
    const viewport = e.currentTarget.closest('.react-flow')?.querySelector<HTMLElement>('.react-flow__viewport')
    if (!viewport) return
    setBusy(true)
    try {
      const { toPng } = await import('html-to-image')
      const bounds = getNodesBounds(getNodes())
      const width = Math.min(4096, Math.max(800, Math.round(bounds.width + 120)))
      const height = Math.min(4096, Math.max(500, Math.round(bounds.height + 120)))
      const vp = getViewportForBounds(bounds, width, height, 0.1, 2, 0.05)
      const url = await toPng(viewport, {
        backgroundColor: getComputedStyle(document.documentElement).getPropertyValue('--bg').trim() || '#0B1020',
        width, height, style: { width: `${width}px`, height: `${height}px`, transform: `translate(${vp.x}px, ${vp.y}px) scale(${vp.zoom})` },
      })
      download(`${name}.png`, await (await fetch(url)).blob())
    } catch (err) {
      toast(`PNG export failed: ${err instanceof Error ? err.message : String(err)}`, 'error')
    } finally { setBusy(false) }
  }
  return (
    <Panel position="top-right">
      <button className="sm" onClick={run} disabled={busy} title="Download the whole graph as PNG">
        {busy ? <Loader2 size={13} className="spin" /> : <ImageDown size={13} />} PNG
      </button>
    </Panel>
  )
}

interface Props {
  nodes: GNode[]
  edges: GEdge[]
  selected?: string | null
  selectedEdge?: string | null
  onSelectNode?: (id: string | null) => void
  onSelectEdge?: (edge: GEdge | null) => void
  direction?: 'LR' | 'TB'
  height?: number | string
  exportName?: string
}

/** Read-only interactive graph: zoom, pan, fit, minimap; selection highlights direct neighbours. */
export default function GraphCanvas({ nodes, edges, selected, selectedEdge, onSelectNode, onSelectEdge, direction = 'LR', height = 560, exportName = 'repolens-graph' }: Props) {
  const { theme } = useApp()
  const pos = useMemo(() => layoutGraph(nodes, edges, direction), [nodes, edges, direction])
  const neighbours = useMemo(() => {
    if (!selected) return null
    const s = new Set([selected])
    for (const e of edges) {
      if (e.source === selected) s.add(e.target)
      if (e.target === selected) s.add(e.source)
    }
    return s
  }, [selected, edges])

  const rfNodes: Node[] = nodes.map((n) => {
    const color = TYPE_COLORS[n.type] ?? TYPE_COLORS.file
    const dim = neighbours && !neighbours.has(n.id)
    return {
      id: n.id, position: pos[n.id], sourcePosition: direction === 'LR' ? Position.Right : Position.Bottom,
      targetPosition: direction === 'LR' ? Position.Left : Position.Top, draggable: false,
      ariaLabel: `${TYPE_LABELS[n.type] ?? n.type}: ${n.label}`,
      data: {
        label: (
          <div className="gnode">
            <span className="gtype" style={{ color }}>{TYPE_LABELS[n.type] ?? n.type}{n.confidence === 'inferred' ? ' (?)' : ''}</span>
            <strong title={n.label}>{n.label}</strong>
            {n.sub && <small title={n.sub}>{n.sub}</small>}
          </div>
        ),
      },
      style: {
        width: NODE_W, padding: 6, borderRadius: 8, background: selected === n.id ? 'var(--elevated)' : 'var(--card)', color: 'var(--text)',
        border: `1px ${n.confidence === 'inferred' ? 'dashed' : 'solid'} ${selected === n.id ? 'var(--text)' : color}`,
        opacity: dim ? 0.28 : 1, transition: 'opacity 150ms',
      },
    }
  })
  const rfEdges: Edge[] = edges.map((e) => {
    const hl = selectedEdge === e.id || (selected != null && (e.source === selected || e.target === selected))
    const color = hl ? '#22D3EE' : e.confidence === 'inferred' ? '#FBBF24' : '#64748B'
    return {
      id: e.id, source: e.source, target: e.target, label: e.label,
      style: { stroke: color, strokeWidth: hl ? 2.2 : 1.2, strokeDasharray: e.confidence === 'inferred' ? '6 4' : undefined,
               opacity: neighbours && !hl ? 0.2 : 1 },
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
      labelStyle: { fill: 'var(--muted)', fontSize: 10 }, labelBgStyle: { fill: 'var(--bg)' }, labelBgPadding: [4, 2],
    }
  })
  const key = nodes.map((n) => n.id).join('|').length + ':' + nodes.length + ':' + edges.length

  if (!nodes.length) return <div className="graph-empty muted">Nothing to draw for the current filters.</div>
  return (
    <div className="graph" style={{ height }}>
      <ReactFlow
        key={key} nodes={rfNodes} edges={rfEdges} fitView fitViewOptions={{ maxZoom: 1.1, padding: 0.15 }} minZoom={0.05} maxZoom={2} forceColorMode={theme}
        nodesConnectable={false} elementsSelectable proOptions={{ hideAttribution: true }}
        onNodeClick={(_, n) => onSelectNode?.(n.id)}
        onEdgeClick={(_, e) => onSelectEdge?.(edges.find((x) => x.id === e.id) ?? null)}
        onPaneClick={() => { onSelectNode?.(null); onSelectEdge?.(null) }}
      >
        <Background color={theme === 'light' ? '#CBD5E1' : '#263247'} gap={22} />
        <Controls showInteractive={false} />
        <MiniMap pannable zoomable nodeColor={(n) => TYPE_COLORS[nodes.find((x) => x.id === n.id)?.type ?? 'file'] ?? '#64748B'}
          maskColor={theme === 'light' ? 'rgba(241,245,249,0.7)' : 'rgba(11,16,32,0.7)'} style={{ background: 'var(--sidebar)' }} />
        <ExportPng name={exportName} />
      </ReactFlow>
    </div>
  )
}

export function Legend({ types }: { types: string[] }) {
  return (
    <div className="legend-row small">
      {types.map((t) => <span key={t}><i style={{ background: TYPE_COLORS[t] }} />{TYPE_LABELS[t] ?? t}</span>)}
      <span><b className="line solid" /> confirmed</span>
      <span><b className="line dashed" /> inferred</span>
    </div>
  )
}

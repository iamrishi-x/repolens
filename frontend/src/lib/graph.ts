import { graphlib, layout } from '@dagrejs/dagre'

export interface GNode { id: string; label: string; type: string; sub?: string; confidence?: string }
export interface GEdge { id: string; source: string; target: string; type: string; confidence: string; label?: string; evidence?: string[] }

export const NODE_W = 200, NODE_H = 54

/** Positions from a dagre layered layout (left-to-right). Deterministic for the same input. */
export function layoutGraph(nodes: GNode[], edges: GEdge[], direction: 'LR' | 'TB' = 'LR') {
  const linked = new Set(edges.filter((e) => e.source !== e.target).flatMap((e) => [e.source, e.target]))
  const connected = nodes.filter((n) => linked.has(n.id))
  // dagre stacks unconnected nodes in one long column; lay them out as a grid below the connected part instead
  const isolated = connected.length ? nodes.filter((n) => !linked.has(n.id)) : []
  const g = new graphlib.Graph({ multigraph: true })
  g.setGraph({ rankdir: direction, nodesep: 24, ranksep: 70, marginx: 10, marginy: 10 })
  g.setDefaultEdgeLabel(() => ({}))
  for (const n of connected.length ? connected : nodes) g.setNode(n.id, { width: NODE_W, height: NODE_H })
  for (const e of edges) if (e.source !== e.target) g.setEdge(e.source, e.target, {}, e.id)
  layout(g)
  const pos: Record<string, { x: number; y: number }> = {}
  let maxX = 0, maxY = 0
  for (const n of connected.length ? connected : nodes) {
    const p = g.node(n.id) as { x: number; y: number } | undefined
    pos[n.id] = { x: (p?.x ?? 0) - NODE_W / 2, y: (p?.y ?? 0) - NODE_H / 2 }
    maxX = Math.max(maxX, pos[n.id].x + NODE_W); maxY = Math.max(maxY, pos[n.id].y + NODE_H)
  }
  // a narrow grid suits the tall canvas: about as wide as the connected part, never more than ~sqrt(n/2) columns
  const cols = Math.max(1, Math.min(isolated.length, Math.max(Math.round(maxX / (NODE_W + 24)), Math.ceil(Math.sqrt(isolated.length / 2)))))
  isolated.forEach((n, i) => {
    pos[n.id] = { x: (i % cols) * (NODE_W + 24), y: maxY + 60 + Math.floor(i / cols) * (NODE_H + 24) }
  })
  return pos
}

export const TYPE_COLORS: Record<string, string> = {
  module: '#818CF8', endpoint: '#22D3EE', controller: '#A78BFA', service: '#34D399', repository: '#FBBF24',
  data_access: '#F59E0B', database: '#F87171', model: '#94A3B8', entrypoint: '#60A5FA', api_client: '#2DD4BF',
  component: '#C084FC', file: '#64748B', handler: '#A78BFA', function: '#34D399', target: '#F87171',
  dependent: '#FBBF24', test: '#94A3B8',
}

export const TYPE_LABELS: Record<string, string> = {
  module: 'Module', endpoint: 'Endpoint', controller: 'Controller / route', service: 'Service', repository: 'Repository',
  data_access: 'Data access', database: 'Data store', model: 'Model / schema', entrypoint: 'Entry point', api_client: 'API client',
  component: 'UI component', file: 'Other file', handler: 'Handler', function: 'Function', target: 'Target', dependent: 'Dependent',
}

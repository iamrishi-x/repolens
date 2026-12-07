import type { NeoGraph } from '../apiGraph'
import type { GEdge, GNode } from './graph'

const CONCEPT_TYPE: Record<string, string> = {
  Module: 'module', APIEndpoint: 'endpoint', Database: 'database', File: 'file', Class: 'component', Interface: 'model', Method: 'function',
  AuthPolicy: 'controller', Directory: 'model', Project: 'module', Test: 'test',
}

export const nodeTitle = (p: Record<string, unknown>, labels: string[] = []) =>
  String(p.name ?? p.fullName ?? p.route ?? p.path ?? labels.join(':'))

/** Neo4j result graph -> GraphCanvas nodes/edges (capped so huge results stay usable). */
export function neoToGraph(g: NeoGraph, max = 400): { nodes: GNode[]; edges: GEdge[]; truncated: number } {
  const nodes = g.nodes.slice(0, max)
  const keep = new Set(nodes.map((n) => n.id))
  const gn: GNode[] = nodes.map((n) => {
    const p = n.properties
    const concept = (p.repolens_concept as string) || n.labels.find((l) => l !== 'RepoLens') || 'Node'
    return {
      id: n.id, type: CONCEPT_TYPE[concept] ?? (n.labels.includes('RepoLens') ? 'file' : 'dependent'), confidence: 'confirmed',
      label: nodeTitle(p, n.labels), sub: `${n.labels.filter((l) => l !== 'RepoLens').join(':')}${p.path ? ` · ${String(p.path)}` : ''}`,
    }
  })
  const ge: GEdge[] = g.relationships.filter((r) => keep.has(r.start) && keep.has(r.end)).map((r) => ({
    id: r.id, source: r.start, target: r.end, type: r.type, label: r.type,
    confidence: r.properties.confidence === 'inferred' ? 'inferred' : 'confirmed',
    evidence: [String(r.properties.evidence ?? r.properties.evidence_file ?? '')].filter(Boolean),
  }))
  return { nodes: gn, edges: ge, truncated: g.nodes.length - nodes.length }
}

import { useState } from 'react'
import type { Project } from '../api'
import Mermaid from '../components/Mermaid'
import { Badge } from '../components/ui'

export default function Architecture({ p }: { p: Project }) {
  const a = p.analysis
  const [q, setQ] = useState('')
  const endpoints = a.endpoints.filter((e) => !q || `${e.method} ${e.path} ${e.file}`.toLowerCase().includes(q.toLowerCase()))

  return (
    <div className="stack">
      <section className="panel">
        <h3>Architecture diagram</h3>
        <Mermaid chart={a.diagrams.architecture} />
        <p className="muted small legend-note">
          Solid arrow: confirmed by import statements resolved inside the repo. Dashed arrow: inferred (heuristic).
          A module followed by (?) has an inferred role. Test-only imports are excluded.
        </p>
      </section>

      {a.diagrams.layers && (
        <section className="panel">
          <h3>Layer diagram <span className="muted small">file roles and the imports between them</span></h3>
          <Mermaid chart={a.diagrams.layers} />
        </section>
      )}

      <section className="panel">
        <h3>Modules</h3>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Module</th><th>Kind</th><th>Confidence</th><th>Evidence</th><th>Files</th><th>Lines</th><th>Languages</th><th>Endpoints</th><th>Data</th></tr></thead>
            <tbody>
              {a.modules.map((m) => (
                <tr key={m.id}>
                  <td className="mono">{m.name}</td><td><span className={`kind ${m.kind}`}>{m.kind}</span></td>
                  <td><Badge value={m.kind_confidence} /></td><td className="small">{m.kind_evidence}</td>
                  <td>{m.code_files}</td><td>{m.lines.toLocaleString()}</td><td>{m.languages.join(', ')}</td>
                  <td>{m.endpoints || ''}</td><td>{m.databases.join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h3>Relationships</h3>
        {a.relationships.length === 0 ? <p className="muted">No cross-module relationships could be confirmed.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>From</th><th>To</th><th>Type</th><th>Count</th><th>Confidence</th><th>Evidence</th></tr></thead>
              <tbody>
                {a.relationships.map((r, i) => (
                  <tr key={i}>
                    <td className="mono">{r.from}</td><td className="mono">{r.to.replace(/^db:/, '🛢 ')}</td><td>{r.type}</td>
                    <td>{r.count}</td><td><Badge value={r.confidence} /></td>
                    <td className="small mono">{r.evidence.slice(0, 2).join('; ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel">
        <h3>HTTP endpoints <span className="muted small">{a.endpoints.length} found</span></h3>
        {a.endpoints.length === 0 ? <p className="muted">No route definitions detected.</p> : (<>
          <input className="filter" placeholder="Filter endpoints…" value={q} onChange={(e) => setQ(e.target.value)} />
          <div className="table-wrap tall">
            <table>
              <thead><tr><th>Method</th><th>Path</th><th>Defined in</th><th>Detected by</th></tr></thead>
              <tbody>
                {endpoints.slice(0, 500).map((e, i) => (
                  <tr key={i}>
                    <td><span className={`method ${e.method}`}>{e.method}</span></td><td className="mono">{e.path}</td>
                    <td className="mono small">{e.file}:{e.line}</td><td className="small muted">{e.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>)}
      </section>

      {a.databases.length > 0 && (
        <section className="panel">
          <h3>Data stores</h3>
          <ul className="plain">
            {a.databases.map((d) => (
              <li key={d.tech}><strong>{d.tech}</strong> <Badge value="confirmed" title="library import found" />{' '}
                <span className="muted">in {d.modules.join(', ') || 'tests only'} · {d.files.length} file(s)</span></li>
            ))}
          </ul>
        </section>
      )}

      <section className="panel">
        <h3>Analysis notes and limitations</h3>
        <ul className="plain">{a.notes.map((n) => <li key={n} className="small">{n}</li>)}</ul>
      </section>
    </div>
  )
}

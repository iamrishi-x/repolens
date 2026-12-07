import { Link } from 'react-router-dom'
import type { Analysis } from '../api'
import { PageHeader, Pager, RequireAnalysis, Stat, usePaged } from '../components/ui'
import { useApp } from '../state'

function Table({ title, rows, unit, note }: { title: string; rows: { path: string; value: number }[]; unit: string; note?: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <section className="panel">
      <h3>{title}</h3>
      {note && <p className="small muted">{note}</p>}
      <ul className="plain bars">
        {rows.map((r) => (
          <li key={r.path}>
            <Link className="mono small ellipsis" to={`/files?path=${encodeURIComponent(r.path)}`} title={r.path}>{r.path}{/\.[^/]+$/.test(r.path) ? '' : '/'}</Link>
            <span className="bar"><i style={{ width: `${(100 * r.value) / max}%` }} /></span>
            <span className="small">{r.value.toLocaleString()} {unit}</span>
          </li>
        ))}
        {!rows.length && <li className="muted small">Nothing to show.</li>}
      </ul>
    </section>
  )
}

function InsightsView({ a }: { a: Analysis }) {
  const ins = a.analysis.insights
  const rels = a.analysis.graph.relationships
  const inferred = rels.filter((r) => r.confidence === 'inferred').length
  const skipped = usePaged(ins.skipped_files, 50)
  return (
    <div className="stack">
      <div className="cards">
        <Stat label="Confirmed relationships" value={rels.length - inferred} />
        <Stat label="Inferred relationships" value={inferred} sub="heuristic, verify before relying on them" />
        <Stat label="Import cycles" value={ins.file_cycles.length} sub={`${ins.module_cycles.length} between modules`} />
        <Stat label="Orphan candidates" value={ins.orphan_candidates === null ? 'n/a' : ins.orphan_candidates.length} />
        <Stat label="Skipped files" value={ins.skipped_files.length} sub={Object.entries(a.stats.skipped_files).map(([k, v]) => `${v} ${k}`).join(', ')} />
      </div>
      {a.warnings.length > 0 && <div className="alert warn">{a.warnings.join(' ')}</div>}
      <div className="grid-2">
        <Table title="Most depended-on files" note="Changes here ripple widely (fan-in, production imports)." unit="importers" rows={ins.fan_in.map((x) => ({ path: x.path, value: x.count }))} />
        <Table title="Files with most dependencies" note="High fan-out often signals orchestration or coupling." unit="imports" rows={ins.fan_out.map((x) => ({ path: x.path, value: x.count }))} />
        <Table title="Largest source files" unit="lines" rows={ins.largest_files.map((x) => ({ path: x.path, value: x.lines }))} />
        <section className="panel">
          <h3>Tests per module</h3>
          <div className="table-wrap"><table>
            <thead><tr><th>Module</th><th>Source files</th><th>Test files</th></tr></thead>
            <tbody>{ins.test_ratio.map((t) => <tr key={t.module}><td className="mono">{t.module}</td><td>{t.code_files}</td><td className={t.test_files ? '' : 'warn-text'}>{t.test_files}</td></tr>)}</tbody>
          </table></div>
          <p className="small muted">Counts test files by naming convention; this is not coverage.</p>
        </section>
      </div>
      <div className="grid-2">
        <section className="panel">
          <h3>Dependency cycles</h3>
          <ul className="plain small mono">{ins.file_cycles.map((c, i) => <li key={i}>{c.slice(0, 6).join(' ↔ ')}{c.length > 6 ? ' …' : ''}</li>)}{!ins.file_cycles.length && <li className="muted">No import cycles detected.</li>}</ul>
        </section>
        <section className="panel">
          <h3>Skipped files</h3>
          <div className="table-wrap"><table><thead><tr><th>File</th><th>Reason</th></tr></thead>
            <tbody>{skipped.rows.map((s) => <tr key={s.path}><td className="mono small">{s.path}</td><td className="small">{s.reason}</td></tr>)}</tbody></table></div>
          <Pager p={skipped} />
        </section>
      </div>
      <section className="panel">
        <h3>Analysis notes and limitations</h3>
        <ul className="plain small">{a.analysis.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      </section>
    </div>
  )
}

export default function Insights() {
  const { analysis } = useApp()
  return (
    <>
      <PageHeader title="Code Insights" subtitle="Hotspots, coupling and gaps derived from the static analysis, with caveats." />
      <RequireAnalysis>{analysis && <InsightsView a={analysis} />}</RequireAnalysis>
    </>
  )
}

import { formatBytes, type Project } from '../api'
import { Stat, langColor } from '../components/ui'

export default function Overview({ p }: { p: Project }) {
  const s = p.stats
  const skipped = Object.entries(s.skipped_dirs).map(([d, n]) => `${d}${n > 1 ? ` ×${n}` : ''}`).join(', ')
  const byCategory = new Map<string, Project['frameworks']>()
  for (const fw of p.frameworks) byCategory.set(fw.category, [...(byCategory.get(fw.category) ?? []), fw])

  return (
    <div className="stack">
      <div className="cards">
        <Stat label="Source files" value={s.code_files} sub={`${s.files.toLocaleString()} files in total`} />
        <Stat label="Lines of code" value={s.code_lines} />
        <Stat label="Modules" value={s.modules} />
        <Stat label="HTTP endpoints" value={s.endpoints} />
        <Stat label="Languages" value={p.languages.length} />
        <Stat label="Size scanned" value={formatBytes(s.size_bytes)} sub={`${s.directories.toLocaleString()} folders`} />
      </div>
      {s.truncated && <div className="alert warn">The scan stopped at 20,000 files; statistics are partial.</div>}

      <div className="grid-2">
        <section className="panel">
          <h3>Project type</h3>
          <div className="chips">{p.project_types.map((t) => <span key={t} className="chip strong">{t}</span>)}</div>
          {skipped && <p className="muted small">Skipped folders: {skipped}</p>}
        </section>

        <section className="panel">
          <h3>Languages <span className="muted small">by lines of code</span></h3>
          <div className="langbar" role="img" aria-label={p.languages.map((l) => `${l.name} ${l.percent}%`).join(', ')}>
            {p.languages.filter((l) => l.percent >= 0.5).map((l) => (
              <span key={l.name} style={{ width: `${l.percent}%`, background: langColor(l.name) }} title={`${l.name} ${l.percent}%`} />
            ))}
          </div>
          <ul className="legend">
            {p.languages.slice(0, 10).map((l) => (
              <li key={l.name}>
                <span className="dot" style={{ background: langColor(l.name) }} /> {l.name}
                <span className="muted"> {l.percent}% · {l.files} files</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="panel">
        <h3>Frameworks & tools</h3>
        {p.frameworks.length === 0 && <p className="muted">No frameworks recognised from the manifests.</p>}
        <div className="fw-groups">
          {[...byCategory].map(([cat, list]) => (
            <div key={cat}>
              <div className="eyebrow">{cat}</div>
              <div className="chips">
                {list.map((fw) => <span key={fw.name} className="chip" title={`${fw.evidence} (${fw.package})`}>{fw.name}</span>)}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <h3>Packages <span className="muted small">detected from manifests</span></h3>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Folder</th><th>Ecosystem</th><th>Kind</th><th>Name</th><th>Deps</th><th>Scripts</th></tr></thead>
            <tbody>
              {p.packages.map((pkg) => (
                <tr key={pkg.path + pkg.ecosystem}>
                  <td className="mono">{pkg.path}</td><td>{pkg.ecosystem}</td><td>{pkg.kind}</td><td>{pkg.name ?? '—'}</td>
                  <td>{pkg.dependencies.length + pkg.dev_dependencies.length}</td>
                  <td className="mono small">{Object.keys(pkg.scripts).slice(0, 6).join(', ') || '—'}</td>
                </tr>
              ))}
              {p.packages.length === 0 && <tr><td colSpan={6} className="muted">No manifests found.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h3>Important configuration files</h3>
        <div className="table-wrap">
          <table>
            <thead><tr><th>File</th><th>Purpose</th></tr></thead>
            <tbody>
              {p.config_files.slice(0, 100).map((c) => <tr key={c.path}><td className="mono">{c.path}</td><td>{c.description}</td></tr>)}
              {p.config_files.length === 0 && <tr><td colSpan={2} className="muted">None detected.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

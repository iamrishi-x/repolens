import { useMemo, useState } from 'react'
import { formatBytes, type FileRec } from '../api'
import { Badge, langColor } from './ui'

interface TreeNode { name: string; path: string; dirs: Map<string, TreeNode>; files: FileRec[]; count: number }

function buildTree(files: FileRec[]): TreeNode {
  const root: TreeNode = { name: '', path: '', dirs: new Map(), files: [], count: 0 }
  for (const f of files) {
    const parts = f.path.split('/')
    let node = root
    node.count++
    for (const part of parts.slice(0, -1)) {
      let next = node.dirs.get(part)
      if (!next) {
        next = { name: part, path: node.path ? `${node.path}/${part}` : part, dirs: new Map(), files: [], count: 0 }
        node.dirs.set(part, next)
      }
      next.count++
      node = next
    }
    node.files.push(f)
  }
  return root
}

export default function FolderExplorer({ files }: { files: FileRec[] }) {
  const tree = useMemo(() => buildTree(files), [files])
  const [open, setOpen] = useState<Set<string>>(() => new Set(['']))
  const [selected, setSelected] = useState<FileRec | null>(null)
  const [filter, setFilter] = useState('')

  const toggle = (path: string) =>
    setOpen((prev) => { const next = new Set(prev); next.has(path) ? next.delete(path) : next.add(path); return next })

  const matches = filter
    ? files.filter((f) => f.path.toLowerCase().includes(filter.toLowerCase())).slice(0, 300)
    : null

  const renderNode = (node: TreeNode, depth: number): React.ReactNode[] => {
    const rows: React.ReactNode[] = []
    for (const dir of [...node.dirs.values()].sort((a, b) => a.name.localeCompare(b.name))) {
      const isOpen = open.has(dir.path)
      rows.push(
        <li key={`d:${dir.path}`}>
          <button className="tree-row" style={{ paddingLeft: depth * 16 + 8 }} onClick={() => toggle(dir.path)} aria-expanded={isOpen}>
            <span className="caret">{isOpen ? '▾' : '▸'}</span> <span className="dir">{dir.name}/</span>
            <span className="muted small">{dir.count}</span>
          </button>
        </li>,
      )
      if (isOpen) rows.push(...renderNode(dir, depth + 1))
    }
    for (const f of [...node.files].sort((a, b) => a.path.localeCompare(b.path))) rows.push(fileRow(f, depth))
    return rows
  }

  const fileRow = (f: FileRec, depth: number, label = f.path.split('/').pop()) => (
    <li key={`f:${f.path}`}>
      <button className={`tree-row${selected?.path === f.path ? ' active' : ''}`} style={{ paddingLeft: depth * 16 + 24 }}
        onClick={() => setSelected(f)}>
        <span className="dot" style={{ background: langColor(f.language) }} /> {label}
        {f.roles.filter((r) => r.role !== 'test').slice(0, 2).map((r) => <span key={r.role} className="role-tag">{r.role}</span>)}
      </button>
    </li>
  )

  return (
    <div className="explorer">
      <section className="panel tree-panel">
        <input className="filter" placeholder="Filter files…" value={filter} onChange={(e) => setFilter(e.target.value)} />
        <ul className="tree">
          {matches ? matches.map((f) => fileRow(f, 0, f.path)) : renderNode(tree, 0)}
          {matches?.length === 0 && <li className="muted">No files match.</li>}
        </ul>
      </section>
      <section className="panel detail-panel">
        {!selected ? <p className="muted">Select a file to see what RepoLens detected in it.</p> : (
          <>
            <h3 className="mono">{selected.path}</h3>
            <div className="kv">
              <span>Language</span><span>{selected.language ?? '—'}</span>
              <span>Lines</span><span>{selected.lines.toLocaleString()}</span>
              <span>Size</span><span>{formatBytes(selected.size)}</span>
            </div>
            {selected.sensitive && <div className="alert warn">Possible secrets file: RepoLens never reads its contents.</div>}
            <h4>Detected roles</h4>
            {selected.roles.length ? (
              <ul className="plain">
                {selected.roles.map((r) => (
                  <li key={r.role}><strong>{r.role}</strong> <Badge value={r.confidence} /> <span className="muted">{r.evidence}</span></li>
                ))}
              </ul>
            ) : <p className="muted">No architectural role detected.</p>}
            {!!selected.endpoints?.length && (<>
              <h4>Endpoints</h4>
              <ul className="plain mono">{selected.endpoints.map((e, i) => <li key={i}>{e.method} {e.path} <span className="muted">line {e.line}</span></li>)}</ul>
            </>)}
            {!!selected.db?.length && (<><h4>Database integrations</h4><p>{selected.db.join(', ')}</p></>)}
            {!!selected.http_calls?.length && (<><h4>HTTP calls</h4><ul className="plain mono">{selected.http_calls.map((c) => <li key={c}>{c}</li>)}</ul></>)}
            {!!selected.imports?.length && (<>
              <h4>Imports ({selected.imports.length})</h4>
              <ul className="plain mono small">{selected.imports.slice(0, 40).map((s, i) => <li key={i}>{s}</li>)}</ul>
            </>)}
          </>
        )}
      </section>
    </div>
  )
}

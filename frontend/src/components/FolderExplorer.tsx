import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, ChevronRight, Target } from 'lucide-react'
import { formatBytes, type FileRec } from '../api'
import { Badge, Method, langColor } from './ui'

interface TreeNode { name: string; path: string; dirs: Map<string, TreeNode>; files: FileRec[]; count: number }

function buildTree(files: FileRec[]): TreeNode {
  const root: TreeNode = { name: '', path: '', dirs: new Map(), files: [], count: 0 }
  for (const f of files) {
    let node = root
    node.count++
    for (const part of f.path.split('/').slice(0, -1)) {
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

const ancestors = (path: string) => path.split('/').slice(0, -1).map((_, i, parts) => parts.slice(0, i + 1).join('/'))

export default function FolderExplorer({ files, selectedPath, onSelect }: { files: FileRec[]; selectedPath: string | null; onSelect: (path: string) => void }) {
  const tree = useMemo(() => buildTree(files), [files])
  const [open, setOpen] = useState<Set<string>>(() => new Set(['', ...(selectedPath ? ancestors(selectedPath) : [])]))
  const [filter, setFilter] = useState('')
  const selected = files.find((f) => f.path === selectedPath) ?? null
  useEffect(() => { if (selectedPath) setOpen((o) => new Set([...o, ...ancestors(selectedPath)])) }, [selectedPath])

  const toggle = (path: string) =>
    setOpen((prev) => { const next = new Set(prev); next.has(path) ? next.delete(path) : next.add(path); return next })
  const matches = filter ? files.filter((f) => f.path.toLowerCase().includes(filter.toLowerCase())).slice(0, 300) : null

  const fileRow = (f: FileRec, depth: number, label = f.path.split('/').pop()) => (
    <li key={`f:${f.path}`}>
      <button className={`tree-row${selectedPath === f.path ? ' active' : ''}${f.skipped ? ' skipped' : ''}`} style={{ paddingLeft: depth * 16 + 24 }}
        onClick={() => onSelect(f.path)} aria-current={selectedPath === f.path}>
        <span className="dot" style={{ background: langColor(f.language) }} /> <span className="ellipsis">{label}</span>
        {f.roles.filter((r) => r.role !== 'test').slice(0, 2).map((r) => <span key={r.role} className="role-tag">{r.role}</span>)}
      </button>
    </li>
  )
  const renderNode = (node: TreeNode, depth: number): React.ReactNode[] => {
    const rows: React.ReactNode[] = []
    for (const dir of [...node.dirs.values()].sort((a, b) => a.name.localeCompare(b.name))) {
      const isOpen = open.has(dir.path)
      rows.push(
        <li key={`d:${dir.path}`}>
          <button className="tree-row" style={{ paddingLeft: depth * 16 + 8 }} onClick={() => toggle(dir.path)} aria-expanded={isOpen}>
            {isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />} <span className="dir">{dir.name}/</span><span className="muted tiny">{dir.count}</span>
          </button>
        </li>,
      )
      if (isOpen) rows.push(...renderNode(dir, depth + 1))
    }
    for (const f of [...node.files].sort((a, b) => a.path.localeCompare(b.path))) rows.push(fileRow(f, depth))
    return rows
  }

  return (
    <div className="split">
      <section className="panel tree-panel">
        <input className="filter" placeholder="Filter files…" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter files" />
        <ul className="tree">
          {matches ? matches.map((f) => fileRow(f, 0, f.path)) : renderNode(tree, 0)}
          {matches?.length === 0 && <li className="muted">No files match.</li>}
        </ul>
      </section>
      <section className="panel detail-panel">
        {!selected ? <p className="muted">Select a file to see what RepoLens detected in it.</p> : (
          <div className="stack-sm">
            <h3 className="mono break">{selected.path}</h3>
            <div className="kv">
              <span>Extension</span><span>{selected.path.includes('.') ? selected.path.split('.').pop() : '—'}</span>
              <span>Language</span><span>{selected.language ?? '—'}</span>
              <span>Lines</span><span>{selected.lines.toLocaleString()}</span>
              <span>Size</span><span>{formatBytes(selected.size)}</span>
              <span>Analysis</span><span>{selected.skipped ? <span className="warn-text">skipped: {selected.skipped}</span> : selected.symbol_method ? `analysed (symbols via ${selected.symbol_method})` : 'analysed'}</span>
            </div>
            {selected.sensitive && <div className="alert warn small">Possible secrets file: RepoLens never reads its contents or sends it anywhere.</div>}
            <Link className="button sm" to={`/impact?type=file&target=${encodeURIComponent(selected.path)}`}><Target size={13} /> Impact analysis</Link>
            <h4>Detected roles</h4>
            {selected.roles.length ? (
              <ul className="plain">{selected.roles.map((r) => <li key={r.role}><strong>{r.role}</strong> <Badge value={r.confidence} /> <span className="muted small">{r.evidence}</span></li>)}</ul>
            ) : <p className="muted small">No architectural role detected.</p>}
            {!!selected.endpoints?.length && (<>
              <h4>Endpoints</h4>
              <ul className="plain mono small">{selected.endpoints.map((e, i) => <li key={i}><Method m={e.method} /> {e.path} <span className="muted">line {e.line}{e.handler ? ` → ${e.handler}` : ''}</span></li>)}</ul>
            </>)}
            {!!selected.symbols?.length && (<>
              <h4>Symbols ({selected.symbols.length})</h4>
              <ul className="plain mono small symbol-list">{selected.symbols.map((s, i) => <li key={i}>{s.name} <span className="muted">{s.kind} · line {s.line}</span></li>)}</ul>
            </>)}
            {!!selected.db?.length && (<><h4>Database integrations</h4><p className="small">{selected.db.join(', ')}</p></>)}
            {!!selected.http_calls?.length && (<><h4>HTTP calls</h4><ul className="plain mono small">{selected.http_calls.map((c) => <li key={c}>{c}</li>)}</ul></>)}
            {!!selected.imports?.length && (<>
              <h4>Imports ({selected.imports.length})</h4>
              <ul className="plain mono small">{selected.imports.slice(0, 40).map((s, i) => <li key={i}>{s}</li>)}</ul>
            </>)}
          </div>
        )}
      </section>
    </div>
  )
}

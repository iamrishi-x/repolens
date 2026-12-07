import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Target, Waypoints, X } from 'lucide-react'
import type { Analysis, Endpoint } from '../api'
import { Badge, Empty, Method, PageHeader, Pager, RequireAnalysis, SortHeader, usePaged, useSort } from '../components/ui'
import { useApp } from '../state'

type SortKey = 'path' | 'method' | 'file' | 'handler' | 'auth'

function Detail({ e, onClose }: { e: Endpoint; onClose: () => void }) {
  return (
    <aside className="drawer panel" aria-label="Endpoint details">
      <div className="row between"><h3><Method m={e.method} /> <span className="mono break">{e.path}</span></h3><button className="icon" onClick={onClose} aria-label="Close"><X size={18} /></button></div>
      <div className="kv">
        <span>Handler</span><span className="mono">{e.handler ?? 'not detected'}</span>
        <span>Detected by</span><span>{e.evidence}{e.handler_method && ` · handler via ${e.handler_method}`}</span>
        <span>Source</span><span className="mono break"><Link to={`/files?path=${encodeURIComponent(e.file)}`}>{e.file}:{e.line}</Link></span>
        <span>Module</span><span className="mono">{e.module}</span>
        <span>Auth hint</span><span>{e.auth ?? 'none detected'}</span>
        <span>Request</span><span className="mono">{e.request ?? 'not in signature'}</span>
        <span>Response</span><span className="mono">{e.response ?? 'not declared'}</span>
      </div>
      <p className="small muted">
        <Badge value="confirmed" /> route declaration found at the source line. Handler{e.handler_method === 'regex' ? ' and auth hints are pattern-based (regex) —' : ' from the Python AST;'} request/response appear only when literally declared; nothing is invented.
      </p>
      <div className="row wrap">
        <Link className="button primary sm" to={`/flows?endpoint=${encodeURIComponent(e.id)}`}><Waypoints size={14} /> Execution flow</Link>
        <Link className="button sm" to={`/impact?type=endpoint&target=${encodeURIComponent(e.id)}`}><Target size={14} /> Impact</Link>
      </div>
    </aside>
  )
}

function ApiView({ a }: { a: Analysis }) {
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [method, setMethod] = useState('')
  const [module, setModule] = useState('')
  const [auth, setAuth] = useState('')
  const eps = a.analysis.endpoints
  const selected = eps.find((e) => e.id === params.get('endpoint')) ?? null
  const list = useMemo(() => eps
    .filter((e) => (!method || e.method === method) && (!module || e.module === module) &&
      (!auth || (auth === 'yes' ? !!e.auth : !e.auth)) &&
      (!q || `${e.path} ${e.file} ${e.handler ?? ''}`.toLowerCase().includes(q.toLowerCase()))), [eps, q, method, module, auth])
  const { sorted, sort, toggle } = useSort<Endpoint, SortKey>(list, 'path', (e, k) => (k === 'file' ? `${e.file}:${String(e.line).padStart(6, '0')}` : e[k] ?? ''))
  const paged = usePaged(sorted, 50)

  if (!eps.length) return <Empty title="No endpoints detected">RepoLens looks for FastAPI/Flask/Django, Express/NestJS, ASP.NET, Spring and Go routers. Routes registered dynamically are not visible to static analysis.</Empty>
  return (
    <div className={selected ? 'with-drawer' : ''}>
      <section className="panel">
        <div className="row wrap">
          <input className="grow" placeholder="Search path, handler or file…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search endpoints" />
          <select value={method} onChange={(e) => setMethod(e.target.value)} aria-label="Method"><option value="">All methods</option>{[...new Set(eps.map((e) => e.method))].sort().map((m) => <option key={m}>{m}</option>)}</select>
          <select value={module} onChange={(e) => setModule(e.target.value)} aria-label="Module"><option value="">All modules</option>{[...new Set(eps.map((e) => e.module))].map((m) => <option key={m}>{m}</option>)}</select>
          <select value={auth} onChange={(e) => setAuth(e.target.value)} aria-label="Auth"><option value="">Any auth</option><option value="yes">Auth hint found</option><option value="no">No auth hint</option></select>
          <span className="muted small">{list.length} of {eps.length}</span>
        </div>
        <div className="table-wrap tall">
          <table>
            <thead><tr>{(['method', 'path', 'handler', 'auth', 'file'] as SortKey[]).map((k) => (
              <SortHeader key={k} k={k} sort={sort} toggle={toggle} label={{ method: 'Method', path: 'Route', handler: 'Handler', auth: 'Auth', file: 'Source' }[k]} />))}</tr></thead>
            <tbody>
              {paged.rows.map((e) => (
                <tr key={e.id} className={selected?.id === e.id ? 'active-row' : ''} tabIndex={0}
                  onClick={() => setParams({ endpoint: e.id })} onKeyDown={(k) => k.key === 'Enter' && setParams({ endpoint: e.id })}>
                  <td><Method m={e.method} /></td><td className="mono">{e.path}</td><td className="mono small">{e.handler ?? '—'}</td>
                  <td className="small">{e.auth ? <span className="warn-text" title={e.auth}>yes</span> : <span className="muted">—</span>}</td>
                  <td className="mono small">{e.file}:{e.line}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Pager p={paged} />
      </section>
      {selected && <Detail e={selected} onClose={() => setParams({})} />}
    </div>
  )
}

export default function ApiExplorer() {
  const { analysis } = useApp()
  return (
    <>
      <PageHeader title="API Explorer" subtitle="HTTP routes declared in source, with handlers, auth hints and declared types." />
      <RequireAnalysis>{analysis && <ApiView a={analysis} />}</RequireAnalysis>
    </>
  )
}

import { useEffect, useState } from 'react'
import { api, type BrowseResult } from '../api'

/** Folder picker backed by the local backend (browsers cannot expose absolute local paths). */
export default function DirPicker({ initial, onPick, onClose }: {
  initial: string; onPick: (path: string) => void; onClose: () => void
}) {
  const [data, setData] = useState<BrowseResult | null>(null)
  const [error, setError] = useState('')

  const load = (path: string) => {
    setError('')
    api.browse(path).then(setData, (e: Error) => setError(e.message))
  }
  useEffect(() => { load(initial) }, [])

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" role="dialog" aria-label="Choose a repository folder" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h3>Choose a repository folder</h3>
          <button className="icon" onClick={onClose} aria-label="Close">×</button>
        </div>
        <div className="mono path-line">{data?.path ?? '…'}</div>
        {error && <div className="alert error">{error}</div>}
        <div className="row wrap">
          {data?.parent && <button onClick={() => load(data.parent!)}>↑ Up</button>}
          {data?.drives.map((d) => <button key={d} onClick={() => load(d)}>{d}</button>)}
        </div>
        <ul className="dir-list">
          {data?.dirs.length === 0 && <li className="muted">No subfolders</li>}
          {data?.dirs.map((d) => (
            <li key={d}>
              <button className="link" onClick={() => load(`${data.path}${/[\\/]$/.test(data.path) ? '' : '/'}${d}`)}>📁 {d}</button>
            </li>
          ))}
        </ul>
        <div className="row end">
          <button onClick={onClose}>Cancel</button>
          <button className="primary" disabled={!data} onClick={() => data && onPick(data.path)}>Select this folder</button>
        </div>
      </div>
    </div>
  )
}

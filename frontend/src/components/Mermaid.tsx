import { useEffect, useState } from 'react'
import mermaid from 'mermaid'

mermaid.initialize({ startOnLoad: false, theme: 'dark', securityLevel: 'strict', fontFamily: 'inherit' })

let counter = 0

export default function Mermaid({ chart }: { chart: string }) {
  const [svg, setSvg] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    const id = `mermaid-${++counter}`
    mermaid
      .render(id, chart)
      .then(({ svg }) => { if (!cancelled) { setSvg(svg); setError('') } })
      .catch((e: unknown) => {
        document.getElementById(`d${id}`)?.remove() // mermaid leaves an error node in <body> on failure
        if (!cancelled) setError(e instanceof Error ? e.message : String(e))
      })
    return () => { cancelled = true }
  }, [chart])

  if (error) {
    return (
      <div className="mermaid-error">
        <strong>Diagram could not be rendered:</strong> {error}
        <pre>{chart}</pre>
      </div>
    )
  }
  return <div className="mermaid" dangerouslySetInnerHTML={{ __html: svg }} />
}

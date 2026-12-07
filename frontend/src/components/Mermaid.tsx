import { useEffect, useState } from 'react'
import type { Mermaid as MermaidApi } from 'mermaid'
import { useApp, type Theme } from '../state'

// Mermaid is large: load it on first use instead of in the main bundle.
let loader: Promise<MermaidApi> | null = null
let initializedFor: Theme | null = null

async function getMermaid(theme: Theme): Promise<MermaidApi> {
  loader ??= import('mermaid').then((m) => m.default)
  const mermaid = await loader
  if (initializedFor !== theme) {
    // strict: labels are HTML-escaped and click handlers disabled, so generated diagrams cannot inject markup
    mermaid.initialize({ startOnLoad: false, theme: theme === 'light' ? 'default' : 'dark', securityLevel: 'strict', fontFamily: 'inherit' })
    initializedFor = theme
  }
  return mermaid
}

let counter = 0

export default function Mermaid({ chart, onSvg }: { chart: string; onSvg?: (svg: string) => void }) {
  const { theme } = useApp()
  const [svg, setSvg] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    const id = `mermaid-${++counter}`
    getMermaid(theme)
      .then((m) => m.render(id, chart))
      .then(({ svg }) => { if (!cancelled) { setSvg(svg); setError(''); onSvg?.(svg) } })
      .catch((e: unknown) => {
        document.getElementById(`d${id}`)?.remove() // mermaid leaves an error node in <body> on failure
        if (!cancelled) setError(e instanceof Error ? e.message : String(e))
      })
    return () => { cancelled = true }
  }, [chart, theme])

  if (error) {
    return (
      <div className="mermaid-error">
        <strong>Diagram could not be rendered:</strong> {error}
        <pre>{chart}</pre>
      </div>
    )
  }
  if (!svg) return <div className="mermaid muted small" aria-busy="true">Rendering diagram…</div>
  return <div className="mermaid" dangerouslySetInnerHTML={{ __html: svg }} />
}

import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import Mermaid from './Mermaid'

interface HastNode { type: string; value?: string; properties?: { className?: string[] }; children?: HastNode[] }

const text = (n?: HastNode): string => n?.value ?? (n?.children ?? []).map(text).join('')

/** GitHub-flavoured Markdown with ```mermaid blocks drawn as diagrams. Links to other docs call onLink. */
export default function Markdown({ source, onLink }: { source: string; onLink?: (name: string) => boolean }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          pre({ node, children }) {
            const code = (node as HastNode | undefined)?.children?.[0]
            if (code?.properties?.className?.includes('language-mermaid')) return <Mermaid chart={text(code).trim()} />
            return <pre>{children}</pre>
          },
          a({ href, children }) {
            const internal = href && !/^[a-z]+:/i.test(href)
            return (
              <a href={href} target={internal ? undefined : '_blank'} rel="noreferrer"
                onClick={(e) => { if (internal && onLink?.(href!)) e.preventDefault() }}>
                {children}
              </a>
            )
          },
        }}
      >
        {source}
      </ReactMarkdown>
    </div>
  )
}

import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, Send, ShieldAlert, Trash2 } from 'lucide-react'
import { api, type ChatReply } from '../api'
import { neo, type GraphAnswer } from '../apiGraph'
import Markdown from '../components/Markdown'
import { PageHeader, RequireAnalysis } from '../components/ui'
import { useApp } from '../state'

interface Msg { role: 'user' | 'assistant'; content: string; reply?: ChatReply; graph?: Omit<GraphAnswer, 'graph'>; error?: boolean }
// Per-project history in sessionStorage: survives reloads and page switches, cleared when the tab closes
// (answers can quote source code, so it is not kept in long-lived localStorage).
const chatKey = (id: string) => `repolens.chat.${id}`
const loadChat = (id: string): Msg[] => {
  try { const v = JSON.parse(sessionStorage.getItem(chatKey(id)) ?? '[]'); return Array.isArray(v) ? v : [] } catch { return [] }
}
const saveChat = (id: string, msgs: Msg[]) => {
  try { sessionStorage.setItem(chatKey(id), JSON.stringify(msgs.slice(-50))) } catch { /* storage full or unavailable */ }
}
const STARTERS = ['What does this project do and how is it structured?', 'Where are HTTP routes defined?',
  'How does data get to the database?', 'What are the entry points?']

function Chat() {
  const { activeId, active, health } = useApp()
  const [msgs, setMsgs] = useState<Msg[]>(() => loadChat(activeId!))
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [graphMode, setGraphMode] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { saveChat(activeId!, msgs); end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, activeId])

  const ask = async (question: string) => {
    if (!question.trim() || busy) return
    const history = msgs.filter((m) => !m.error).map(({ role, content }) => ({ role, content }))
    setMsgs((m) => [...m, { role: 'user', content: question }])
    setQ(''); setBusy(true)
    try {
      if (graphMode) {
        const { graph: _g, ...g } = await neo.ask(activeId!, question)  // answered from Neo4j via approved query templates
        setMsgs((m) => [...m, { role: 'assistant', content: g.answer, graph: g }])
      } else {
        const reply = await api.chat(activeId!, question, history)
        setMsgs((m) => [...m, { role: 'assistant', content: reply.answer, reply }])
      }
    } catch (e) {
      setMsgs((m) => [...m, { role: 'assistant', content: (e as Error).message, error: true }])
    } finally { setBusy(false) }
  }

  return (
    <div className="chat">
      <div className="chat-context small">
        <label className="check small" title="Answer from the Neo4j knowledge graph (sync the project first)"><input type="checkbox" checked={graphMode} onChange={(e) => setGraphMode(e.target.checked)} /> Graph mode</label>
        Asking about <strong>{active?.name}</strong> ·{' '}
        {health?.ai.mock ? <span className="warn-text"><ShieldAlert size={13} /> AI chat unavailable (mock mode): deterministic search only. <Link to="/settings/ai">Configure Fable</Link></span>
          : <span>Answers by {health?.ai.model}; only the selected snippets are sent.</span>}
        <div className="spacer" />
        {msgs.length > 0 && <button className="sm" onClick={() => setMsgs([])}><Trash2 size={13} /> Clear</button>}
      </div>
      <div className="chat-log" aria-live="polite">
        {!msgs.length && (
          <div className="starters">
            <p className="muted">Ask anything about this repository. Answers cite files and line ranges.</p>
            {STARTERS.map((s) => <button key={s} onClick={() => ask(s)}>{s}</button>)}
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={`msg ${m.role}${m.error ? ' error' : ''}`}>
            {m.role === 'assistant' && !m.error ? <Markdown source={m.content} /> : <p>{m.content}</p>}
            {m.graph && (
              <div className="sources">
                <span className="tiny muted">Graph template: {m.graph.template_title ?? m.graph.template}</span>
                {m.graph.references.map((r) => <Link key={r} className="source" to={`/files?path=${encodeURIComponent(r.split(':')[0])}`}>{r}</Link>)}
              </div>
            )}
            {m.reply && (
              <div className="sources">
                {m.reply.sources.map((s) => (
                  <Link key={`${s.path}:${s.start}`} className="source" to={`/files?path=${encodeURIComponent(s.path)}`} title={s.why.join(', ')}>
                    {s.path}:{s.start}-{s.end}{s.symbol ? ` · ${s.symbol}` : ''}
                  </Link>
                ))}
                <span className="tiny muted">{m.reply.sent_to_provider ? `${m.reply.context_chars.toLocaleString()} characters of redacted context sent to ${m.reply.model}` : 'Nothing was sent to an AI provider.'}</span>
              </div>
            )}
          </div>
        ))}
        {busy && <div className="msg assistant"><Loader2 size={14} className="spin" /> Thinking…</div>}
        <div ref={end} />
      </div>
      <form className="chat-input" onSubmit={(e) => { e.preventDefault(); ask(q) }}>
        <textarea value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about the code… (Enter to send, Shift+Enter for a new line)" rows={2}
          aria-label="Question" onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(q) } }} />
        <button className="primary" type="submit" disabled={!q.trim() || busy} aria-label="Send"><Send size={16} /></button>
      </form>
    </div>
  )
}

export default function Ask() {
  return (
    <>
      <PageHeader title="Ask Your Code" subtitle="Questions answered from retrieved files, symbols and routes, with references." />
      <RequireAnalysis><ChatForActive /></RequireAnalysis>
    </>
  )
}

function ChatForActive() {
  const { activeId } = useApp()
  return <Chat key={activeId} />  // remount per project so one project's history never overwrites another's
}

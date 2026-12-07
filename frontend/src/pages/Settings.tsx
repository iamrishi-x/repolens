import { useEffect, useState } from 'react'
import { CheckCircle2, KeyRound, Loader2, PlugZap, Save, XCircle } from 'lucide-react'
import { api, type AIStatus, type GeneralSettings } from '../api'
import { PageHeader } from '../components/ui'
import { useApp } from '../state'

export function SettingsAI() {
  const { refreshHealth, toast } = useApp()
  const [status, setStatus] = useState<AIStatus | null>(null)
  const [form, setForm] = useState({ provider: 'auto', model: '', base_url: '', effort: 'high', timeout_seconds: 600 })
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState<'' | 'save' | 'test'>('')
  const [test, setTest] = useState<{ ok: boolean; text: string } | null>(null)

  const apply = (s: AIStatus) => {
    setStatus(s)
    setForm({ provider: s.requested, model: s.fable_model, base_url: s.fable_base_url.startsWith('https://api.anthropic.com') ? '' : s.fable_base_url,
              effort: s.fable_effort, timeout_seconds: s.fable_timeout_seconds })
  }
  useEffect(() => { api.aiSettings().then(apply, (e: Error) => toast(e.message, 'error')) }, [])

  const save = async (extra: Record<string, unknown> = {}) => {
    setBusy('save'); setTest(null)
    try {
      apply(await api.saveAiSettings({ ...form, ...(key ? { api_key: key } : {}), ...extra }))
      setKey('')
      refreshHealth()
      toast('AI provider settings saved.', 'ok')
    } catch (e) { toast((e as Error).message, 'error') } finally { setBusy('') }
  }
  const runTest = async () => {
    setBusy('test'); setTest(null)
    try {
      const r = await api.testAi()
      setTest({ ok: r.ok, text: r.status === 'mock' ? 'Mock provider active: no external connection is made.' : `Connected. Model available: ${r.display_name} (${r.model}).` })
    } catch (e) { setTest({ ok: false, text: (e as Error).message }) } finally { setBusy('') }
  }

  return (
    <div className="stack narrow">
      <PageHeader title="AI Provider" subtitle="Claude Fable via the official Anthropic SDK, or the offline mock provider." />
      {status && (
        <section className="panel">
          <h3>Status</h3>
          <div className="kv">
            <span>Active</span><span>{status.mock ? <span className="warn-text">Mock provider (offline)</span> : <span className="ok-text">{status.label}</span>}</span>
            <span>Model</span><span className="mono">{status.model}</span>
            <span>API key</span><span>{status.key_configured ? <span className="ok-text">configured — {status.key_source}</span> : 'not configured'}</span>
            <span>Endpoint</span><span className="mono">{status.fable_base_url}</span>
          </div>
          <div className="row wrap">
            <button onClick={runTest} disabled={!!busy}>{busy === 'test' ? <Loader2 size={14} className="spin" /> : <PlugZap size={14} />} Test connection</button>
            {test && <span className={test.ok ? 'ok-text small' : 'error-text small'}>{test.ok ? <CheckCircle2 size={14} /> : <XCircle size={14} />} {test.text}</span>}
          </div>
        </section>
      )}
      <form className="panel stack-sm" onSubmit={(e) => { e.preventDefault(); save() }}>
        <h3>Configuration</h3>
        <label>Provider
          <select value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })}>
            <option value="auto">Auto — Fable when an API key is configured, otherwise mock</option>
            <option value="fable">Claude Fable (requires an API key)</option>
            <option value="mock">Mock (offline, deterministic)</option>
          </select>
        </label>
        <label>Model identifier<input className="mono" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="claude-fable-5-2" /></label>
        <label>API base URL <span className="muted small">(optional; blank = Anthropic API)</span>
          <input className="mono" value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="https://api.anthropic.com" />
        </label>
        <div className="row wrap">
          <label>Effort
            <select value={form.effort} onChange={(e) => setForm({ ...form, effort: e.target.value })}>{['low', 'medium', 'high', 'xhigh', 'max'].map((x) => <option key={x}>{x}</option>)}</select>
          </label>
          <label>Timeout (seconds)<input type="number" min={10} max={3600} value={form.timeout_seconds} onChange={(e) => setForm({ ...form, timeout_seconds: +e.target.value })} /></label>
        </div>
        <label><KeyRound size={14} /> Session API key
          <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder={status?.key_configured ? '•••••••• (configured)' : 'sk-ant-…'} />
        </label>
        <p className="small muted">
          A key entered here is kept in the backend's memory only and is cleared when the backend stops. It is never stored on disk,
          in the browser, or returned by the API. For a persistent key, set <span className="mono">FABLE_API_KEY</span> in <span className="mono">repolens/.env</span> (see <span className="mono">.env.example</span>) and restart the backend.
        </p>
        <div className="row end">
          {status?.key_source?.startsWith('session') && <button type="button" onClick={() => save({ clear_session_key: true })}>Forget session key</button>}
          <button className="primary" type="submit" disabled={!!busy}>{busy === 'save' ? <Loader2 size={14} className="spin" /> : <Save size={14} />} Save</button>
        </div>
      </form>
    </div>
  )
}

export function SettingsGeneral() {
  const { toast } = useApp()
  const [s, setS] = useState<GeneralSettings | null>(null)
  const [dirs, setDirs] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.general().then((g) => { setS(g); setDirs(g.extra_ignored_dirs.join('\n')) }, (e: Error) => toast(e.message, 'error')) }, [])
  if (!s) return <p className="muted"><Loader2 size={14} className="spin" /> Loading…</p>

  const save = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true)
    try {
      const g = await api.saveGeneral({ extra_ignored_dirs: dirs.split('\n').map((d) => d.trim()).filter(Boolean), max_file_kb: s.max_file_kb, max_files: s.max_files })
      setS(g); setDirs(g.extra_ignored_dirs.join('\n'))
      toast('Settings saved. They apply to the next analysis.', 'ok')
    } catch (err) { toast((err as Error).message, 'error') } finally { setBusy(false) }
  }
  return (
    <div className="stack narrow">
      <PageHeader title="General Settings" subtitle="Scan rules. Changes apply the next time a project is analyzed." />
      <form className="panel stack-sm" onSubmit={save}>
        <h3>Ignore rules</h3>
        <p className="small muted">Always ignored: <span className="mono">{s.builtin_ignored_dirs.join(', ')}</span>, plus any folder containing a Python virtual environment.</p>
        <label>Additional folder names to ignore (one per line)
          <textarea className="mono" rows={5} value={dirs} onChange={(e) => setDirs(e.target.value)} placeholder={'generated\nfixtures'} />
        </label>
        <h3>Limits</h3>
        <div className="row wrap">
          <label>Max file size to read (KB)<input type="number" min={16} max={10240} value={s.max_file_kb} onChange={(e) => setS({ ...s, max_file_kb: +e.target.value })} /></label>
          <label>Max files per scan<input type="number" min={100} max={200000} value={s.max_files} onChange={(e) => setS({ ...s, max_files: +e.target.value })} /></label>
        </div>
        <div className="row end"><button className="primary" type="submit" disabled={busy}><Save size={14} /> Save</button></div>
      </form>
      <section className="panel small">
        <h3>Storage</h3>
        <div className="kv"><span>Analysis data</span><span className="mono break">{s.data_dir}</span><span>Generated docs</span><span className="mono break">{s.output_dir}</span></div>
      </section>
    </div>
  )
}

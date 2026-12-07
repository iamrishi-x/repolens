import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, type Analysis, type Health, type Progress, type ProjectMeta } from './api'

interface Toast { id: number; message: string; kind: 'ok' | 'error' | 'info' }
interface AppState {
  health: Health | null
  refreshHealth: () => void
  projects: ProjectMeta[]
  projectsLoaded: boolean
  refreshProjects: () => Promise<void>
  activeId: string | null
  setActiveId: (id: string | null) => void
  active: ProjectMeta | null
  analysis: Analysis | null
  analysisError: string | null
  progress: Progress | null
  startAnalysis: (id?: string) => Promise<void>
  toast: (message: string, kind?: Toast['kind']) => void
  theme: Theme
  toggleTheme: () => void
}
export type Theme = 'dark' | 'light'

const Ctx = createContext<AppState | null>(null)
const ACTIVE_KEY = 'repolens.activeProject'  // a project id only; never secrets
const THEME_KEY = 'repolens.theme'

const readActive = () => { try { return localStorage.getItem(ACTIVE_KEY) } catch { return null } }
const readTheme = (): Theme => {
  try {
    const t = localStorage.getItem(THEME_KEY)
    if (t === 'dark' || t === 'light') return t
  } catch { /* storage unavailable */ }
  return window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<Health | null>(null)
  const [projects, setProjects] = useState<ProjectMeta[]>([])
  const [projectsLoaded, setProjectsLoaded] = useState(false)
  const [activeId, setActive] = useState<string | null>(readActive)
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [analysisError, setAnalysisError] = useState<string | null>(null)
  const [progress, setProgress] = useState<Progress | null>(null)
  const [toasts, setToasts] = useState<Toast[]>([])
  const nextToast = useRef(1)
  const [theme, setTheme] = useState<Theme>(readTheme)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem(THEME_KEY, theme) } catch { /* storage unavailable */ }
  }, [theme])
  const toggleTheme = useCallback(() => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), [])

  const toast = useCallback((message: string, kind: Toast['kind'] = 'info') => {
    const id = nextToast.current++
    setToasts((t) => [...t, { id, message, kind }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === 'error' ? 7000 : 4000)
  }, [])

  const refreshHealth = useCallback(() => { api.health().then(setHealth, (e: Error) => toast(e.message, 'error')) }, [toast])
  const refreshProjects = useCallback(async () => {
    try { setProjects(await api.projects()) } catch (e) { toast((e as Error).message, 'error') } finally { setProjectsLoaded(true) }
  }, [toast])

  const setActiveId = useCallback((id: string | null) => {
    setActive(id)
    try { id ? localStorage.setItem(ACTIVE_KEY, id) : localStorage.removeItem(ACTIVE_KEY) } catch { /* storage unavailable */ }
  }, [])

  useEffect(() => { refreshHealth(); refreshProjects() }, [refreshHealth, refreshProjects])

  const active = projects.find((p) => p.id === activeId) ?? null
  useEffect(() => {  // fall back to the most recent project when the stored one is gone
    if (projectsLoaded && (!activeId || !active) && projects.length) setActiveId(projects[0].id)
    if (projectsLoaded && !projects.length && activeId) setActiveId(null)
  }, [projectsLoaded, projects, activeId, active, setActiveId])

  // load the analysis of the active project whenever a new analysis exists
  const analysisKey = active ? `${active.id}:${active.analysis_id ?? ''}` : ''
  useEffect(() => {
    setAnalysisError(null)
    if (!active || !active.analysis_id) { setAnalysis(null); return }
    let cancelled = false
    api.analysis(active.id).then((a) => { if (!cancelled) setAnalysis(a) },
      (e: Error) => { if (!cancelled) { setAnalysis(null); setAnalysisError(e.message) } })
    return () => { cancelled = true }
  }, [analysisKey])

  // poll progress while the active project is being analysed
  const running = active?.analysis_status === 'running'
  useEffect(() => {
    if (!active || !running) { setProgress(null); return }
    let stop = false
    const tick = async () => {
      try {
        const p = await api.progress(active.id)
        if (stop) return
        setProgress(p)
        if (p.status === 'running') { setTimeout(tick, 700); return }
        await refreshProjects()
        if (p.status === 'failed') toast(`Analysis failed: ${p.error ?? 'unknown error'}`, 'error')
        else toast(p.status === 'partial' ? 'Analysis finished with warnings (partial results).' : 'Analysis complete.', p.status === 'partial' ? 'info' : 'ok')
      } catch (e) { if (!stop) toast((e as Error).message, 'error') }
    }
    tick()
    return () => { stop = true }
  }, [active?.id, running])

  const startAnalysis = useCallback(async (id?: string) => {
    const target = id ?? activeId
    if (!target) return
    try {
      await api.analyze(target)
      await refreshProjects()
      toast('Analysis started.', 'info')
    } catch (e) { toast((e as Error).message, 'error') }
  }, [activeId, refreshProjects, toast])

  return (
    <Ctx.Provider value={{ health, refreshHealth, projects, projectsLoaded, refreshProjects, activeId, setActiveId, active,
      analysis: analysis && active && analysis.analysis_id === active.analysis_id ? analysis : null,
      analysisError, progress, startAnalysis, toast, theme, toggleTheme }}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>
            {t.message}
            <button className="icon" aria-label="Dismiss" onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))}>×</button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export function useApp(): AppState {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useApp outside AppProvider')
  return ctx
}

import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import Shell from './components/Shell'
import { Empty } from './components/ui'
import { AppProvider } from './state'
import './styles.css'

// Each page is its own chunk: React Flow, Markdown and Mermaid load only on the pages that use them.
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Projects = lazy(() => import('./pages/Projects'))
const AddRepository = lazy(() => import('./pages/AddRepository'))
const Architecture = lazy(() => import('./pages/Architecture'))
const Modules = lazy(() => import('./pages/Modules'))
const Dependencies = lazy(() => import('./pages/Dependencies'))
const ApiExplorer = lazy(() => import('./pages/ApiExplorer'))
const Flows = lazy(() => import('./pages/Flows'))
const Files = lazy(() => import('./pages/Files'))
const Docs = lazy(() => import('./pages/Docs'))
const Ask = lazy(() => import('./pages/Ask'))
const Impact = lazy(() => import('./pages/Impact'))
const Insights = lazy(() => import('./pages/Insights'))
const Neo4jConnection = lazy(() => import('./pages/Neo4j').then((x) => ({ default: x.Neo4jConnection })))
const Neo4jSchema = lazy(() => import('./pages/Neo4j').then((x) => ({ default: x.Neo4jSchema })))
const Neo4jBrowser = lazy(() => import('./pages/Neo4j').then((x) => ({ default: x.Neo4jBrowser })))
const Neo4jCypher = lazy(() => import('./pages/Neo4j').then((x) => ({ default: x.Neo4jCypher })))
const GraphSync = lazy(() => import('./pages/GraphSync'))
const MigrationStudio = lazy(() => import('./pages/Migration'))
const SettingsAI = lazy(() => import('./pages/Settings').then((m) => ({ default: m.SettingsAI })))
const SettingsGeneral = lazy(() => import('./pages/Settings').then((m) => ({ default: m.SettingsGeneral })))

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <AppProvider>
        <Shell>
          <Suspense fallback={<p className="muted"><Loader2 size={14} className="spin" /> Loading…</p>}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/projects" element={<Projects />} />
              <Route path="/projects/new" element={<AddRepository />} />
              <Route path="/architecture" element={<Architecture />} />
              <Route path="/modules" element={<Modules />} />
              <Route path="/dependencies" element={<Dependencies />} />
              <Route path="/api-explorer" element={<ApiExplorer />} />
              <Route path="/flows" element={<Flows />} />
              <Route path="/files" element={<Files />} />
              <Route path="/docs" element={<Docs />} />
              <Route path="/docs/*" element={<Docs />} />
              <Route path="/ask" element={<Ask />} />
              <Route path="/impact" element={<Impact />} />
              <Route path="/insights" element={<Insights />} />
              <Route path="/neo4j" element={<Neo4jConnection />} />
              <Route path="/neo4j/schema" element={<Neo4jSchema />} />
              <Route path="/neo4j/browser" element={<Neo4jBrowser />} />
              <Route path="/neo4j/cypher" element={<Neo4jCypher />} />
              <Route path="/knowledge-graph" element={<GraphSync />} />
              <Route path="/migration" element={<MigrationStudio />} />
              <Route path="/settings/ai" element={<SettingsAI />} />
              <Route path="/settings/general" element={<SettingsGeneral />} />
              <Route path="*" element={<Empty title="Page not found" action={<Link className="button" to="/">Go to dashboard</Link>} />} />
            </Routes>
          </Suspense>
        </Shell>
      </AppProvider>
    </BrowserRouter>
  </StrictMode>,
)

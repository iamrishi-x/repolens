# RepoLens architecture

```mermaid
flowchart TB
    UI[React + Vite frontend] -->|/api via Vite proxy| API[FastAPI app/main.py]
    API --> JOBS[Background jobs app/jobs.py]
    JOBS --> SCAN[Scanner app/scanner.py]
    SCAN --> SYM[Symbols app/symbols.py<br/>Python AST + regex fallback]
    SCAN --> AN[Analyzer app/analyzer.py<br/>modules, graph, cycles, insights]
    JOBS --> STORE[(JSON store backend/data)]
    API --> DOCS[Docs app/docs.py]
    DOCS --> OUT[(generated/&lt;project&gt;/*.md)]
    API --> RET[Retrieval + chat app/retrieval.py]
    API --> IMP[Flows + impact app/impact.py]
    DOCS --> AI[Provider factory app/ai]
    RET --> AI
    AI --> MOCK[Mock provider]
    AI -.->|only with an API key| FABLE[(Claude Fable via Anthropic SDK)]
```

## Backend (`backend/app`)

| Module | Responsibility |
|---|---|
| `main.py` | Routes, `{"error": {code, message}}` envelope, localhost-only host check, access log |
| `config.py` | Paths, `.env` loading, non-secret settings (`data/settings.json`), session API key held in memory |
| `security.py` | Root validation, `safe_join` traversal/link guard, secret file detection, redaction |
| `store.py` | Project registry (the approved roots), analysis JSON, activity log; atomic writes |
| `jobs.py` | One background analysis thread per project; stage + percent progress; restart recovery |
| `scanner.py` | Walk with ignore rules, size/depth/file limits; languages, manifests, frameworks, roles, routes, imports |
| `symbols.py` | Python `ast` symbols, calls and route handlers (auth/DTO from signatures); regex fallbacks elsewhere |
| `analyzer.py` | Modules, import resolution (Python, JS/TS, Go, Java; C# namespaces inferred), Python call graph, evidence graph, Tarjan cycles, orphans, hotspots, Mermaid |
| `docs.py` | 8 grounded documents, per-document AI sections, storage, edits, zip export |
| `retrieval.py` | IDF-weighted keyword retrieval over files/symbols/routes and snippet selection; chat |
| `impact.py` | Static execution flows from endpoints; reverse-dependency impact analysis |
| `ai/` | `base_provider`, `fable_provider` (Anthropic SDK), `mock_provider`, `model_factory`, `prompt_templates` |

### Evidence and confidence

Every relationship carries `confidence` (`confirmed` or `inferred`), `evidence` and a `method`:

| Relationship | Method | Confidence |
|---|---|---|
| file imports file | import statement resolved to a file in the repo | confirmed |
| function calls function | Python AST call resolved through imports | confirmed |
| file exposes endpoint | route declaration at a source line | confirmed |
| file/module depends_on data store | DB library import (read/write direction not claimed) | confirmed |
| module depends_on module (C#) | `using` matches a namespace declared in the repo | inferred |
| frontend calls backend | URL literal matches a backend route prefix | inferred |

Execution flows and impact analysis are explicitly labelled as static analysis, not runtime tracing.

### Data layout

```text
backend/data/projects/<id>/project.json    registry entry, status, summary, activity
backend/data/projects/<id>/analysis.json   full analysis (schema_version 2.0)
backend/data/settings.json                 non-secret settings
generated/<id>/*.md, diagrams/*.mmd        generated + edited documentation, meta.json
```

## Frontend (`frontend/src`)

- `state.tsx`: active project, analysis loading keyed by `analysis_id`, progress polling, toasts.
- `components/Shell.tsx`: sidebar navigation, project selector, global search, provider status.
- `components/GraphCanvas.tsx`: React Flow plus a dagre layout. Selecting a node highlights its neighbours; inferred edges are dashed; minimap, zoom and fit are built in.
- `pages/*`: one file per navigation entry. Every page that needs data is wrapped in `RequireAnalysis`, which handles the empty, running, failed and not-analyzed states.

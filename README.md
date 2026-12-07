# RepoLens

**Understand your codebase. Visualize your architecture. Document everything.**

RepoLens is a local-first codebase intelligence tool. Point it at a repository on your machine and it scans the
files (never executing them), detects languages, frameworks, modules, HTTP routes, symbols and data stores, builds an
evidence-backed dependency graph, and generates editable documentation. With a Claude API key, Claude Fable writes
the prose and answers questions about the code. Without one, everything still works in a clearly labelled mock mode.

| Area | What you get |
|---|---|
| Workspace | Dashboard with real metrics, multiple projects, background analysis with progress |
| Understand | Architecture explorer (React Flow + Mermaid), modules, dependencies (cycles, orphans), API explorer, execution flows, file explorer |
| Documentation | README, ARCHITECTURE, INSTALLATION, API_REFERENCE, DEVELOPMENT_GUIDE, MODULES, DEPENDENCIES, CONTRIBUTING; editor, live preview, section regeneration, export |
| Intelligence | Ask Your Code (retrieval with file:line citations), impact analysis, code insights |
| Knowledge graph (V3) | Neo4j connection + diagnostics, schema explorer with compatibility adapter, graph browser, read-only Cypher workspace, idempotent repository sync, 14 graph views, graph-mode Q&A — see [NEO4J_V3_PROGRESS.md](NEO4J_V3_PROGRESS.md) |
| Migration Studio (V3) | Legacy → target mapping candidates, engineer verification, parity analysis, coverage reports (Markdown/CSV) |
| Experience | Light/dark theme (sun/moon in the top bar), PNG export of any graph, keyboard search (↑/↓/Enter), sortable + paged tables, chat history kept per tab |

## Requirements

- Python 3.11+ (verified with 3.13)
- Node.js 20+ (verified with 24.14)

## Setup (Windows PowerShell)

```powershell
cd repolens\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt

cd ..\frontend
npm install
```

On macOS/Linux use `python3 -m venv .venv` and `.venv/bin/python` in place of the Windows paths.

## Run (two terminals)

```powershell
# Terminal 1 — backend API on http://127.0.0.1:8000 (OpenAPI docs at /docs)
cd repolens\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2 — web app on http://127.0.0.1:5173
cd repolens\frontend
npm run dev
```

Open http://127.0.0.1:5173 → **Add Repository** → choose a folder → the analysis starts automatically.

## Enable Claude Fable (optional)

Copy `.env.example` to `.env` in the `repolens` folder and set `FABLE_API_KEY` (or `ANTHROPIC_API_KEY`), then
restart the backend. You can also paste a key in **Settings → AI Provider**; that key lives in backend memory
only and is gone when the backend stops. The key never reaches the browser, disk storage, logs or generated files.

The adapter uses the official Anthropic Python SDK with model `claude-fable-5-2` (streaming, configurable effort,
server-side refusal fallback, bounded retries). **Test connection** checks the key and model with a metadata call
that generates no tokens.

## Tests

```powershell
cd repolens\backend
.\.venv\Scripts\python.exe -m pytest -q             # 23 tests: security, scanning, analysis, docs, providers, API, concurrency
.\.venv\Scripts\python.exe -m ruff check .          # lint (incl. bugbear + bandit security rules)
.\.venv\Scripts\python.exe -m ruff format --check . # formatting

cd ..\frontend
npm test                                           # vitest
npm run build                                      # strict type-check (incl. unused code) + production build
```

Browser end-to-end suite (52 checks: every page and primary action, console errors, accessible names, mobile drawer).
It adds, edits and removes a project, so run it against an isolated stack with an empty data folder:

```powershell
# terminal A — isolated backend
$env:REPOLENS_DATA_DIR = "$env:TEMP\repolens-e2e\data"; $env:REPOLENS_OUTPUT_DIR = "$env:TEMP\repolens-e2e\generated"
cd repolens\backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8011
```
```powershell
# terminal B — isolated frontend (--bypass-lock lets it run next to your normal dev server)
$env:REPOLENS_API_URL = "http://127.0.0.1:8011"; cd repolens\frontend; npx vite --port 5175 --strictPort --bypass-lock
```
```powershell
# terminal C — run (needs Google Chrome; set CHROME_PATH if it is not in the default location)
cd repolens\frontend
$env:BASE_URL = "http://127.0.0.1:5175"; $env:E2E_REPO = (Resolve-Path ..\backend\tests\fixtures\sample_repo).Path
npm run e2e
```

## Safety model

- Repository code, scripts, tests and package managers are **never executed**; files are read as data.
- Only folders you add are read. Paths are canonicalized; traversal and links pointing outside the root are rejected.
- `.env`, keys, certificates and credential files are never read; secret-looking values are redacted before any
  excerpt is sent to the model. Only selected snippets are sent, never the whole repository.
- Generated docs are written to `generated/<project-id>/`, never into your repository.
- The API only answers requests addressed to `localhost`, which blocks DNS-rebinding attacks.

More: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/SETUP.md](docs/SETUP.md) · [BUILD_PROGRESS.md](BUILD_PROGRESS.md)

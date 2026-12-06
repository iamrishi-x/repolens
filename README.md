# RepoLens

Scans a local codebase and generates developer documentation: overview, architecture (Mermaid diagrams), modules,
installation, dev setup, execution flow, API and configuration docs. Exports README.md, ARCHITECTURE.md,
INSTALLATION.md and `.mmd` diagrams.

- `backend/` — FastAPI. Scanner (`app/scanner.py`), analyzer (`app/analyzer.py`), doc builder (`app/docs.py`),
  AI providers (`app/ai.py`), API (`app/main.py`). Results stored as JSON in `backend/data/projects/`.
- `frontend/` — React + Vite + TypeScript dashboard. Talks to the backend only through the Vite `/api` proxy.

## Setup (Windows PowerShell)

```powershell
cd repolens\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

cd ..\frontend
npm install
```

## Run (two terminals)

```powershell
# Terminal 1: backend on http://127.0.0.1:8000
cd repolens\backend
$env:ANTHROPIC_API_KEY = "sk-ant-..."   # optional; without it the offline mock provider is used
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2: dashboard on http://127.0.0.1:5173
cd repolens\frontend
npm run dev
```

Open http://127.0.0.1:5173, enter or browse to a folder, click **Scan repository**, then open **Documentation**.

## AI provider

| Setting | Behaviour |
|---|---|
| `ANTHROPIC_API_KEY` (or `ANTHROPIC_AUTH_TOKEN`) set | Docs written by Claude Fable 5.2 (`claude-fable-5-2`, streaming, effort `high`, server-side refusal fallback) |
| No key | Offline mock provider: docs built from static analysis only |
| `REPOLENS_PROVIDER=mock` or `fable` | Force a provider (the UI can also pick per run) |

The key is read only by the backend. Before anything is sent to the model, `.env`/key files are skipped
entirely, example env files are reduced to variable names, and secret-looking values are redacted.

## Accuracy rules

Diagrams and tables are produced by static analysis, not the AI. Every module kind and relationship is labelled
**confirmed** (import resolved to a file in the repo, DB library import, route decorator) or **inferred**
(heuristics such as a frontend URL literal matching a backend route prefix, or C# `using` namespaces). Inferred
edges are dashed; inferred module roles show `(?)`.

## Tests

```powershell
cd repolens\backend
.\.venv\Scripts\python.exe -m tests.test_core
```

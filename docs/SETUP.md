# Setup and operations

## First run (Windows PowerShell, verified)

```powershell
cd repolens\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd repolens\frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173. API reference: http://127.0.0.1:8000/docs.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `AI_PROVIDER` | `auto` | `auto` (Fable if a key exists), `fable`, `mock` |
| `FABLE_API_KEY` / `ANTHROPIC_API_KEY` | — | Claude API key, read by the backend only |
| `FABLE_MODEL` | `claude-fable-5-2` | Model identifier |
| `FABLE_BASE_URL` | Anthropic API | Only for an Anthropic-compatible gateway |
| `FABLE_EFFORT` | `high` | `low` … `max` |
| `FABLE_TIMEOUT_SECONDS` | `600` | Per-request timeout |
| `REPOLENS_DATA_DIR` | `backend/data` | Analysis storage |
| `REPOLENS_OUTPUT_DIR` | `generated` | Generated documentation |

Put them in `repolens/.env` (see `.env.example`) or in the environment. Provider, model, effort, timeout and base
URL can also be changed in **Settings → AI Provider** (stored in `backend/data/settings.json`, never the key).
Ignore rules and size limits are in **Settings → General**.

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Cannot reach the RepoLens backend" | Start the backend on port 8000 |
| "Choose folder…" says the picker is unavailable | Type the absolute path; the native dialog needs a desktop session |
| Analysis shows **Partial** | The file limit was hit or files were unreadable; see the warning and General Settings |
| Docs show **Stale** | The project was re-analyzed after generation; regenerate |
| Provider errors (401, rate limit, timeout) | Check the key and model in Settings → AI Provider → Test connection, or switch to Mock |

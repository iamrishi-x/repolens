# RepoLens — Build Progress

Contract: `chatgpt reference/prompts/MASTER_PROMPT.md`. Checklist: `chatgpt reference/BUILD_CHECKLIST.md`.

## Phase 0 — Workspace reconnaissance (done)

- Workspace: `repolens/` already contained a working MVP (FastAPI scanner/analyzer, mock + Fable providers,
  React/Vite dashboard with 4 tabs, JSON storage, 1 backend test file). Audited and extended, not rebuilt.
- Toolchain: Node 24.14.1, npm 11.11, Python 3.13 (`py -3.13`), Chrome for headless UI checks. No Anthropic key set.
- `chatgpt reference/` kept untouched as the build kit.

### Decisions
| Topic | Decision | Why |
|---|---|---|
| Storage | JSON files (`backend/data/`), schema-versioned | Original brief mandated JSON storage; reference only "prefers" SQLite |
| Fable contract | Anthropic Python SDK 2.17, model `claude-fable-5-2` | Verified from installed SDK signatures + Claude API reference; no guessed endpoints |
| Styling | Hand-written CSS with design tokens from `UI_REFERENCE.md` | Existing code; avoids adding Tailwind/shadcn build layers |
| Graph | React Flow (`@xyflow/react`) + dagre layout; Mermaid for export | Reference stack |
| Folder selection | Native OS dialog opened by the local backend, plus manual path | Reference forbids arbitrary server filesystem browsing; old `/api/browse` removed |
| Symbols | Python `ast`; regex fallback for JS/TS, C#, Java, Go (labelled `regex`) | Tree-sitter would add native build deps |

## Phases

Status is updated as work is verified (see sections below).

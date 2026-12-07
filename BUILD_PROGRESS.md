# RepoLens — Build Progress

Contract: `chatgpt reference/prompts/MASTER_PROMPT.md`. Checklist: `chatgpt reference/BUILD_CHECKLIST.md`.
Last updated: 2026-12-07. Status: **all phases (0–8) implemented; final QA complete (23 backend + 3 unit + 46 browser checks green). Fable live calls not exercised (no API key on this machine).**

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Storage | JSON files (`backend/data/`), `schema_version` 2.0, atomic writes | Original brief mandated JSON storage; reference only "prefers" SQLite |
| Fable contract | Anthropic Python SDK 2.17, model `claude-fable-5-2`, streaming, `fallbacks="default"` | Verified against installed SDK signatures (`beta.messages.stream`, `models.retrieve`) and the Claude API reference; nothing guessed |
| Styling | Hand-written CSS with the `UI_REFERENCE.md` tokens | Existing code; no Tailwind/shadcn build layer needed |
| Graph | `@xyflow/react` 13 + `@dagrejs/dagre` layout; Mermaid for export | Reference stack |
| Folder selection | Native OS dialog opened by the local backend (`/api/system/pick-folder`) + manual path | Reference forbids arbitrary filesystem browsing; old `/api/browse` removed |
| Symbols | Python `ast`; regex fallback for JS/TS, C#, Java, Kotlin, Go, Rust, Ruby, PHP (labelled `regex`) | Tree-sitter would add native build dependencies |
| Not added | TanStack Query, Zustand, Recharts, Tailwind | Simple fetch + context sufficed; charts would be decorative |

## Phase log

| Phase | Result | Evidence |
|---|---|---|
| 0 Recon | Existing MVP audited and extended, not rebuilt | — |
| 1 Foundation | App shell, 17 routes, nav per IA, project selector, global search, onboarding | Headless Chrome screenshots of every route |
| 2 Scanning | Approved roots, traversal/link guards, ignore rules (+configurable), secret exclusion, size/binary/depth/file limits, background jobs with progress, partial/failed states | `test_safe_join_blocks_traversal`, `test_validate_root_rejects_bad_roots`, `test_symlink_outside_root_is_not_followed` (junction on Windows), `test_ignore_rules_secrets_and_limits` |
| 3 Architecture | Evidence graph (entities + typed relationships with confidence/method), React Flow explorer (3 panes, filters, search, inspector, minimap), Mermaid view + SVG/.mmd export, modules, dependencies (focus mode, cycles, orphans) | `test_relationships_have_evidence_and_confidence`, `test_mermaid_is_well_formed`, `test_insights` |
| 4 Documentation | 8 documents + diagrams; deterministic first, AI sections when configured; editor/preview, save, regenerate section/doc, copy, export one/all; stale detection; never written into repos | `test_mock_docs_are_grounded_and_secret_free`, `test_full_flow` (edit → export, fixture untouched), vitest `markdown.test.ts` |
| 5 API & flows | Routes for FastAPI/Flask/Django/Express/Nest/ASP.NET/Spring/Go with handler, auth hint, request/response from signatures; static execution flow | `test_endpoints_with_handlers_auth_and_dto`, `test_execution_flow_and_impact`; skillshare: 196/198 Go handlers resolved |
| 6 Fable & chat | Provider adapter (typed errors, bounded retries, timeout, health check), mock provider, settings + test connection, session key in memory only, retrieval chat with citations | `test_fable_errors_are_typed`, `test_retrieval_cites_sources_and_skips_secrets`, `test_settings_never_return_secrets` |
| 7 Impact & insights | Reverse-dependency impact (file/module/endpoint/symbol), callers, endpoints, tests, docs links; fan-in/out, largest files, cycles, orphan candidates, test ratio, skipped files | `test_execution_flow_and_impact`, live API check (symbol impact) |
| 8 Hardening | Visual QA fixed: `/api-explorer` proxied to backend (proxy now `^/api/`), tall graphs (isolated-node grid, module grouping in impact), missing activity, Windows CRLF breaking Go handler parsing, Python `from x import y` parsing across lines, retrieval ranking (IDF + coordination), same-second stale check (now `analysis_id`) | Re-screenshots; all suites green |

## Verified commands (2026-12-07, Windows 11, Python 3.13.0, Node 24.14.1)

```text
backend> .\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt   -> exit 0
backend> .\.venv\Scripts\python.exe -m pytest -q                                                 -> 23 passed
backend> .\.venv\Scripts\python.exe -m ruff check . ; ruff format --check .                      -> clean
frontend> npm run e2e (isolated stack, see README)                                               -> 52/52
frontend> npm test                                                                               -> 3 passed
frontend> npm run build                                                                          -> tsc clean, built
backend> .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000          -> serving
frontend> npm run dev                                                                            -> http://127.0.0.1:5173
```

Live end-to-end (through the Vite proxy): added fixture, `repolens`, `skillshare` (2,742 files, 198 routes, 3,109 relationships, ~7 s);
re-analysis → docs stale; Python flow `GET /api/items` → `list_items` → `fetch_all` → SQLite; mock chat citations;
doc edit persisted into zip export; Fable selected without key → `provider_not_configured`.

## Checklist status

Foundation ✅ · Scanning ✅ · Understanding ✅ · Documentation ✅ · AI ✅ (except "Fable adapter follows verified contract" is verified by SDK
introspection and error-path tests, not a live call) · Quality ✅ (keyboard/focus basics, responsive drawer ≤1024 px; no automated
browser E2E suite — UI verified by headless screenshots).

## Final QA and polish (`prompts/FINAL_QA_AND_POLISH.md`, 2026-12-07)

| Audit | What ran | Result |
|---|---|---|
| Engineering | `ruff check` (E, F, W, bugbear, bandit), `ruff format --check`, `pytest`, `vitest`, `tsc` with `noUnusedLocals/Parameters`, `vite build` | all clean: 23 + 3 tests |
| Functional | New browser E2E suite `frontend/e2e/smoke.mjs` (Chrome DevTools protocol, no deps), isolated stack | 46/46: onboarding → add → analyze → every route → graph/inspector/Mermaid → search → API drawer → flow → files → docs generate/edit/save/reload/section-regenerate/export/regenerate-with-edits → chat → impact → settings → re-analyze → remove → mobile drawer; no console errors |
| Accessibility | E2E checks every visible control has an accessible name on every page | pass |
| Security | grep for secrets in stored data, generated docs, logs; exec primitives; browser storage; raw HTML; key values in bundle | clean (only the active project id in localStorage; Mermaid SVG sanitized by `securityLevel: strict`; react-markdown without raw HTML) |
| Visual | compared with both wireframes | added breadcrumbs and source line ranges in the inspector |

Bugs found and fixed during QA (each with a regression test):
1. **Removing a project during analysis resurrected its folder** and crashed the job → removal now returns 409 while analysing (button disabled), and the job never recreates a removed project (`test_analysis_never_resurrects_a_removed_project`, `test_full_flow`).
2. **Windows `PermissionError` on atomic replace** when a reader held `project.json` → 500 on Analyze → registry reads take the lock and the write retries briefly (`test_registry_survives_concurrent_reads_and_writes`).
3. **Phantom "running" job** after a failed start blocked re-analysis and removal forever → start rolls back (`test_failed_start_leaves_no_phantom_job`).
4. Missing document returned 400 → now 404; Modules page no longer requests MODULES.md before it exists.
5. Stored HTTP URL literals could keep credentials/query tokens → `scrub_url` (`test_url_literals_are_scrubbed`).
6. Lint findings fixed: unused imports, loop-variable capture, exception chaining, `sha1(usedforsecurity=False)` for project ids.

## Frontend polish round (plan: usability, light theme + PNG, performance)

| Item | Result |
|---|---|
| Paging + sorting (API Explorer, Modules, Impact, Insights) | `usePaged`/`useSort` + `Pager`/`SortHeader` in `components/ui.tsx`; pure helpers in `lib/table.ts` (vitest) |
| Keyboard search | combobox ARIA, ↑/↓/Enter/Esc |
| Chat history | sessionStorage per project (cleared with the tab); chat remounts per project |
| Light theme | token block in `styles.css`, pre-paint script in `index.html`, Mermaid + React Flow follow the theme |
| PNG export | `html-to-image` + React Flow bounds helpers, on every graph |
| Performance | Mermaid loaded on demand, every route lazy: main chunk **1,491 KB → 293 KB** (gzip 427 → 94 KB) |
| Verification | tsc clean, vitest 5/5, build OK, browser E2E **52/52** (new: PNG blob 80 KB, keyboard search, sort both ways, chat restore, theme persist) |

## V3 — Neo4j knowledge graph & Migration Studio

See [NEO4J_V3_PROGRESS.md](NEO4J_V3_PROGRESS.md): 33 backend tests (incl. 6 against a disposable Neo4j), 59/59 browser checks.

## Known limitations / blockers

- **Fable live calls untested here**: no `FABLE_API_KEY`/`ANTHROPIC_API_KEY` on this machine. To enable: set the key in `repolens/.env`,
  restart the backend, Settings → AI Provider → Test connection.
- Route prefixes applied in other files (`include_router(prefix=…)`, `app.use('/x', router)`) are not joined to routes (documented in-app).
- Non-Python call graphs are file-level imports only; C# dependencies are namespace-based (marked inferred).
- Graph export is via Mermaid (SVG/.mmd); the React Flow canvas itself has no PNG export.
- Native folder picker needs a desktop session (falls back to manual path with a clear message).

## Next action

None required for the MVP. Suggested next steps: run with a real key and review AI-written docs on a large repo; add tree-sitter
for non-Python call graphs; resolve cross-file router prefixes.

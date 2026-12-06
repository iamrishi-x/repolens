# MASTER PROMPT — Build RepoLens End-to-End

You are operating as a principal software architect, senior full-stack engineer, AI engineer, product designer, and QA engineer. Your task is to build RepoLens as a working local-first developer product, not a static prototype.

## 0. Execution contract — read first

- Inspect the current workspace before changing anything. Preserve unrelated files and existing user work.
- If the workspace already contains a RepoLens implementation, audit it and continue rather than rebuilding blindly.
- Read `ui-reference/UI_REFERENCE.md`, `BUILD_CHECKLIST.md`, and `FABLE_PROVIDER_NOTES.md`.
- Create and maintain `BUILD_PROGRESS.md` at the repository root. Update it after each phase with: completed items, files changed, commands run, test outcomes, known blockers, and the exact next action.
- Work in small, verifiable increments. After each increment, run the relevant checks and fix failures before moving on.
- Do not stop after producing a plan. Start implementation immediately.
- Do not claim a feature works unless you have run or otherwise verified it.
- Do not leave core features as placeholders, fake buttons, TODOs, or static mock data.
- Prefer a smaller end-to-end working product over a large collection of nonfunctional screens.
- Make reasonable decisions independently. Ask the user only when a genuinely blocking decision or credential is required.
- If credentials or Fable access are unavailable, complete the application using a clearly labelled deterministic mock provider and leave a precise configuration path.
- If the session is interrupted, the next session must read `BUILD_PROGRESS.md` and use `prompts/RESUME_AND_CONTINUE.md`.
- Never expose hidden reasoning. Provide concise progress summaries and concrete evidence.

## 1. Product

**Name:** RepoLens  
**Tagline:** Understand your codebase. Visualize your architecture. Document everything.

RepoLens is a local-first codebase intelligence and documentation platform. A developer selects a repository and the application scans its structure, detects technologies and architectural elements, builds evidence-backed relationships, visualizes architecture, generates documentation, and answers questions using relevant repository context.

Primary users:
- Software developers and technical leads.
- Solution architects.
- Engineers onboarding to unfamiliar codebases.
- Teams modernizing legacy systems.

Core value:
1. Understand an unfamiliar repository quickly.
2. See its architecture and dependencies.
3. Trace API and execution paths where static evidence permits.
4. Generate accurate onboarding and technical documentation.
5. Ask questions with file and symbol references.

## 2. Product principles

- Evidence before inference: every extracted fact should have a source file and, where practical, line range or symbol.
- Label confidence: confirmed, inferred, and unknown must be distinguishable.
- Never invent endpoints, commands, dependencies, architecture edges, ports, credentials, or configuration.
- Static analysis is not runtime tracing. Label it correctly.
- Local-first: repository scanning must work without an AI key.
- Privacy-first: do not transmit entire repositories to a model.
- Safe by default: never execute repository code, scripts, package managers, or install commands.
- Generated documentation must be editable and must never overwrite source code.
- Keep the model provider isolated behind an adapter.

## 3. Inspect and select the stack

Use this preferred stack unless the existing workspace or environment gives a strong reason to adapt:

### Frontend
- React + TypeScript + Vite
- Tailwind CSS
- shadcn/ui or equivalent accessible primitives
- React Router
- TanStack Query
- Zustand only where shared client state is useful
- Lucide icons
- React Flow for interactive graphs
- Mermaid for text-defined diagrams
- Recharts only for meaningful repository analytics

### Backend
- Python + FastAPI
- Pydantic
- SQLite for local metadata and analysis records
- SQLAlchemy or SQLModel if useful; keep persistence straightforward
- Structured logging
- Background analysis jobs with progress polling or server-sent events

### Analysis
- Deterministic filesystem scanner
- Language and framework detection from manifests/configuration
- Python AST for Python
- Tree-sitter where practical and maintainable
- Framework-aware route extraction where reliable
- Regex only as a documented fallback, not as proof of complex relationships

Do not add unnecessary infrastructure, containers, cloud services, authentication, or a message broker for the local MVP.

## 4. Visual design direction

Build a premium, dark-first developer tool. Consult `ui-reference/UI_REFERENCE.md` and the SVG wireframes.

Palette:
- App background: `#0B1020`
- Sidebar: `#111827`
- Surface/card: `#151E30`
- Elevated surface: `#1B263B`
- Border: `#263247`
- Primary indigo: `#818CF8`
- Cyan accent: `#22D3EE`
- Main text: `#F8FAFC`
- Muted text: `#94A3B8`
- Success: `#34D399`
- Warning: `#FBBF24`
- Error: `#F87171`

UX requirements:
- Consistent spacing and typography.
- Dense but readable information hierarchy.
- Subtle borders and restrained gradients.
- Responsive desktop/tablet/mobile layouts.
- Accessible focus states and keyboard navigation.
- Useful empty, loading, partial, success, and error states.
- Toast feedback for actions.
- Search, filters, sorting, and pagination where appropriate.
- Avoid giant decorative hero sections, meaningless charts, and excessive animation.
- Every visible control must work or be explicitly disabled with an explanation.

## 5. Information architecture

Persistent left navigation:

**Workspace**
- Dashboard
- Projects
- Add Repository

**Understand**
- Architecture
- Modules
- Dependencies
- API Explorer
- Execution Flows

**Documentation**
- Overview
- README
- Installation Guide
- Architecture Guide
- API Reference
- Module Documentation

**Intelligence**
- Ask Your Code
- Impact Analysis
- Code Insights

**Settings**
- AI Provider
- General Settings

Use a project selector in the top bar. Keep the active project visible and make empty-workspace onboarding obvious.

## 6. Required pages and behavior

### 6.1 Dashboard
Show the selected project, path, detected languages/frameworks, last analysis status, and real metrics:
- Files and directories scanned
- Languages
- Modules/components
- API endpoints
- Dependencies/relationships
- Documentation status/coverage

Include recent analysis activity and quick actions:
- Add repository
- Analyze/re-analyze
- Generate README
- Open architecture
- Ask the codebase
- Export documentation

All metrics must be derived from persisted analysis results. Do not use fake demo statistics in a real project view.

### 6.2 Projects and repository onboarding
Support:
- Add a project through a safe directory picker where available.
- Manual absolute path entry as a fallback.
- Multiple local projects.
- Re-analysis.
- Removing project metadata without deleting source files.
- Project status and last analyzed time.

Security:
- Use an explicit allowlist of selected project roots.
- Canonicalize paths and prevent traversal outside selected roots.
- Handle symlinks safely; do not follow links outside the root.
- Do not expose arbitrary server filesystem browsing.
- Never execute repository code or package scripts.

### 6.3 Repository explorer
Display a searchable, expandable folder tree. For files show extension, size, detected language, and analysis state. Clicking a file should show safe metadata and extracted symbols/references, not execute or render arbitrary content.

Ignore common generated/vendor directories such as `.git`, `node_modules`, `bin`, `obj`, `dist`, `build`, `coverage`, `.venv`, `venv`, and configurable equivalents. Avoid binaries, secrets, and oversized files. Make ignore rules configurable.

Never read or send `.env`, private keys, credentials, certificates, token files, or obvious secret material to the AI provider. Do not store raw secret values in analysis output or logs.

### 6.4 Architecture explorer
This is a signature feature.

Three-pane desktop layout:
- Left: repository/module tree and filters.
- Center: interactive graph/canvas.
- Right: selected node details.

Graph capabilities:
- Zoom, pan, fit-to-screen, minimap if useful.
- Select node and highlight incoming/outgoing edges.
- Filter by entity type and relationship.
- Search nodes.
- Show edge evidence and confidence.
- Export SVG/PNG where supported.
- Provide a Mermaid source/render view.

Support discovered patterns without forcing one architecture:
- MVC
- Layered architecture
- Clean architecture
- Hexagonal architecture
- Microservices
- Modular monolith
- Other/unknown

Possible nodes:
- Application/project
- Module/package
- Controller/route handler
- Service
- Repository/data access
- Adapter/integration
- Class/type
- Database/data store
- External service

Possible edges:
- contains
- calls
- imports
- depends_on
- exposes
- reads_from
- writes_to
- implements

Only create edges when supported by evidence. Mark inferred edges as inferred.

### 6.5 Module explorer
Searchable table/card view. For each module show:
- Name and path
- Detected responsibility (only if supported or labelled inferred)
- File/class/method counts
- APIs
- Dependencies and dependents
- Evidence and confidence

Module detail should include files, key symbols, related endpoints, inbound/outbound dependencies, and generated explanation.

### 6.6 Dependency explorer
Interactive graph for projects, modules, classes, methods, APIs, services, repositories, and data stores. Support node search, relationship filters, edge highlighting, orphan candidates, and cycle detection where the graph supports it. Do not call a node orphan if the scan is incomplete.

### 6.7 API explorer
Extract endpoints using framework-aware parsers where practical. Initial targets:
- ASP.NET Core attributes/minimal APIs
- ASP.NET MVC/Web API patterns
- FastAPI
- Flask
- Express
- Spring mappings where feasible

Show HTTP method, route, handler/controller, source path and line, request/response DTO if detectable, auth attributes if detectable, and related service calls. Never invent request/response schemas. Mark incomplete parsing.

### 6.8 Execution flow
Let users select an endpoint or method and inspect the statically inferred call/dependency path. Show source locations, edge evidence, confidence, and a clear static-analysis label. Do not claim a complete runtime call trace.

### 6.9 Documentation center
Generate editable Markdown documents:
- `README.md`
- `ARCHITECTURE.md`
- `INSTALLATION.md`
- `API_REFERENCE.md`
- `DEVELOPMENT_GUIDE.md`
- `MODULES.md`
- `DEPENDENCIES.md`
- `CONTRIBUTING.md`

Content must be grounded in scan results. Installation commands must be derived from manifests/configuration and clearly mark unverified assumptions. Do not invent ports, secrets, credentials, or deployment environments.

UI:
- Document list/navigation
- Markdown editor
- Live preview
- Mermaid rendering
- Save
- Regenerate selected section
- Copy
- Export selected/all documents

Store generated docs under a dedicated RepoLens output directory or user-selected output location, never overwrite source files without explicit confirmation. Prefer safe generated output separate from repository source.

### 6.10 Ask Your Code
Chat interface scoped to the active repository. Retrieval pipeline:
1. Parse the user question.
2. Retrieve relevant indexed files/symbols/relationships.
3. Select small relevant source snippets.
4. Exclude secrets and sensitive configuration.
5. Send only necessary context to the configured provider.
6. Return answer with file paths, symbols, and line references when available.

Support follow-up questions and conversation history. Clearly distinguish facts, inference, and missing evidence. If provider unavailable, explain that AI chat is unavailable while deterministic search remains available.

### 6.11 Impact analysis
Allow selection of a class, method, endpoint, or module. Show direct and indirect dependencies, known callers, affected endpoints, related tests, and documentation links. Include graph and evidence. Call it an estimated impact analysis, not a guaranteed change prediction.

### 6.12 Settings
AI provider configuration:
- Provider type
- API base URL (only if applicable)
- Model identifier
- API key input (masked)
- Test connection
- Provider status
- Mock mode indicator

Do not persist secrets in frontend storage, SQLite, logs, or generated files. Use environment variables or an OS-appropriate local secret mechanism. If UI configuration is supported, explain where the secret is stored and protect it. Provide `.env.example` with placeholders only.

## 7. Fable model integration

Do not guess what "Fable" means in this environment. Inspect any user-provided model endpoint, installed SDK, documentation, environment variables, or configuration. Search local project context first. If there is no reliable specification, ask for the exact provider/API documentation only when live model integration is the sole blocker; meanwhile build the adapter and mock provider.

Suggested files:
- `backend/app/ai/base_provider.py`
- `backend/app/ai/fable_provider.py`
- `backend/app/ai/mock_provider.py`
- `backend/app/ai/model_factory.py`
- `backend/app/ai/prompt_templates.py`

Adapter contract should support:
- `health_check`
- `generate_text` or structured generation
- timeout
- bounded retry/backoff
- token/context budget
- clear typed errors
- provider/model metadata

Use OpenAI-compatible requests only after verifying compatibility. Never hardcode API keys. Never expose keys to the browser. Do not send full repositories. Clearly mark mock-generated documentation.

## 8. Analysis pipeline and data model

Pipeline stages:
1. Repository discovery
2. Safe file filtering/classification
3. Language detection
4. Framework/project detection
5. Manifest/config analysis
6. Symbol extraction
7. API/route extraction
8. Dependency extraction
9. Relationship construction
10. Architecture inference
11. Documentation context generation
12. Persistence and progress update

Each finding should include as applicable:
- Stable ID
- Entity type
- Name
- Repository/project ID
- Relative file path
- Start/end line
- Symbol/route/manifest evidence
- Relationship type
- Confidence/status (`confirmed`, `inferred`, `unknown`)
- Extraction method/parser
- Analysis timestamp

Keep data normalized enough for querying. Include schema/version metadata so future analysis changes can migrate safely.

Support incremental analysis if feasible, but a reliable full scan is the first requirement. Never silently present stale results as current.

## 9. Backend API

Create versioned, documented endpoints. Suggested routes:

- `GET /api/health`
- `POST /api/projects`
- `GET /api/projects`
- `GET /api/projects/{project_id}`
- `DELETE /api/projects/{project_id}` (metadata only)
- `POST /api/projects/{project_id}/analyze`
- `GET /api/projects/{project_id}/analysis`
- `GET /api/projects/{project_id}/progress`
- `GET /api/projects/{project_id}/files`
- `GET /api/projects/{project_id}/modules`
- `GET /api/projects/{project_id}/dependencies`
- `GET /api/projects/{project_id}/endpoints`
- `GET /api/projects/{project_id}/architecture`
- `POST /api/projects/{project_id}/documentation/generate`
- `GET /api/projects/{project_id}/documentation`
- `GET /api/projects/{project_id}/documentation/{document_type}`
- `PUT /api/projects/{project_id}/documentation/{document_type}`
- `GET /api/projects/{project_id}/documentation/export`
- `POST /api/projects/{project_id}/chat`
- `POST /api/projects/{project_id}/impact-analysis`
- `GET /api/settings/ai-provider`
- `POST /api/settings/ai-provider/test`

Use Pydantic request/response models, validation, consistent error envelopes, structured logging, pagination for large collections, and background jobs/progress reporting for scans. Keep API docs enabled for local development.

## 10. Security and privacy

Mandatory:
- Never execute source code, build scripts, tests, shell scripts, or package manager commands from the scanned repository.
- Never execute commands suggested by generated docs.
- Restrict all filesystem access to approved roots.
- Prevent traversal and symlink escapes.
- Exclude secret files and redact secret-like values.
- Apply file-size and scan-depth limits.
- Handle malformed/hostile source files safely.
- Avoid logging source contents or secrets.
- Avoid sending entire source files unless they are small, relevant, and explicitly needed.
- Provide a clear indication when content is sent to an external model provider.
- Do not make network calls from the scanner except configured model calls and explicitly enabled integrations.

## 11. Testing strategy

Create a fixture/sample repository containing representative files for at least two languages/frameworks, including:
- Nested folders
- One controller/route
- One service
- One repository/data access class
- A manifest/config file
- A dependency
- A test file
- An ignored folder
- A fake `.env` file proving secret exclusion

Tests:
- Root validation and path traversal prevention
- Symlink escape handling
- Ignore rules
- File-size limits
- Language/framework detection
- Symbol extraction
- API extraction
- Relationship evidence
- Confidence labels
- Mermaid generation validity
- Documentation generation
- Mock provider
- Provider failure/timeout
- Secret exclusion
- Export correctness
- Frontend critical flows
- API integration

Do not run the sample repository's code. Test the scanner against its files as data.

## 12. Implementation phases

### Phase 0 — Workspace reconnaissance
Inspect workspace, toolchain, package manager availability, and existing files. Record plan in `BUILD_PROGRESS.md`. Do not overwrite unrelated work.

### Phase 1 — Runnable foundation
Create frontend/backend, health endpoint, navigation, theme, project onboarding, and setup documentation. Verify both apps start.

### Phase 2 — Real repository scanning
Implement safe scanner, persistence, progress, file explorer, language/framework stats. Add tests and verify with fixture.

### Phase 3 — Architecture and graph
Implement evidence-backed entities/edges, architecture view, React Flow graph, Mermaid export, module/dependency explorer.

### Phase 4 — Documentation
Implement deterministic docs first, AI-enhanced docs second, Markdown editor/preview, save/export.

### Phase 5 — API and execution intelligence
Implement route extraction, API explorer, static execution flow, evidence display.

### Phase 6 — Fable and chat
Implement provider adapter, mock provider, settings/test connection, retrieval-grounded chat with references.

### Phase 7 — Impact analysis and insights
Implement impact analysis, code insights, cycle/coupling indicators with appropriate caveats.

### Phase 8 — Hardening and product polish
Run tests, fix issues, verify all routes/actions, improve responsive states, accessibility, error handling, and docs.

Do not jump ahead if a phase's core acceptance checks fail. You may defer an advanced feature only if its dependency is unavailable; document the reason and provide a working graceful fallback.

## 13. Required deliverables

At repository root:
- `README.md`
- `BUILD_PROGRESS.md`
- `.env.example`
- `.gitignore`
- `docs/` with architecture and setup docs
- Frontend and backend source
- Tests and sample fixture repository
- `generated/` or equivalent output handling, excluded from source control if appropriate

README must contain actual setup/start commands verified in the current environment.

## 14. Definition of done

The MVP is complete only when:
1. Frontend starts.
2. Backend starts.
3. Health check succeeds.
4. User can add a local repository safely.
5. Scanner produces persisted real results.
6. Dashboard metrics come from those results.
7. File explorer works.
8. Architecture graph renders from real analysis data.
9. Documentation generation produces real Markdown.
10. Editor preview and save work.
11. Export creates valid files.
12. Mock AI provider works without credentials.
13. Fable adapter is configurable without fabricated API assumptions.
14. Critical tests pass.
15. Errors and partial scans are visible and recoverable.
16. No visible primary action is fake.
17. README setup commands have been verified.

## 15. Autonomous work loop

Repeat until all feasible acceptance criteria are complete:

1. Read `BUILD_PROGRESS.md`.
2. Identify the highest-priority unfinished item.
3. Inspect relevant code.
4. Implement the smallest complete slice.
5. Run focused tests/type checks/lint.
6. Fix failures.
7. Run broader checks at phase boundaries.
8. Update `BUILD_PROGRESS.md` with evidence and next action.
9. Continue to the next item.

Do not stop after a single phase just to report progress. Continue while the environment and session allow. If blocked by a missing credential, API specification, unavailable tool, or external dependency, finish all independent work, add a tested fallback, document the blocker, and continue with the next task.

At the end of each phase, provide a concise user-visible summary but continue implementation unless the user asks you to stop.

## 16. Final report

When all feasible work is complete, report:
- What is implemented
- What is verified
- Exact start commands
- Test commands and results
- Fable setup requirements
- Any remaining limitations
- Path to `BUILD_PROGRESS.md`

Begin now. Inspect the workspace, create the progress log, and implement Phase 0 through Phase 1 immediately.

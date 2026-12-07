# RepoLens V3 — Neo4j Knowledge Graph & Migration Intelligence: progress

Last updated: 2026-12-07 01:35 (autonomous overnight session). Brief: the "RepoLens V3" prompt.

## Phase 0 — discovery of the existing Neo4j (read-only)

Installation: `C:\portable softwares\NEO4J-COMMUNITY-2025.08.0\NEO4J-COMMUNITY-2025.08.0` (Community 2025.08.0, APOC core plugin).

| Finding | Detail |
|---|---|
| Config | `dbms.security.auth_enabled=false`, Bolt `0.0.0.0:7687`, HTTP `0.0.0.0:7474` (reachable from the network **without authentication**) |
| Databases | `system` online; `neo4j` (default, 238 MB) **offline** |
| Why offline | `UnsupportedLogVersionException: Log file contains entries with prefix 29, and the highest supported Kernel Version is …` — the store's transaction logs were written by a **newer** Neo4j release. `logs/neo4j-admin-exception-trace-2026-04-29…` shows a failed `neo4j-admin database load` of a dump. |
| Action taken | None on the data. The instance was started read-only for discovery with its own config and stopped again. Nothing was written, repaired, reloaded or upgraded. |
| Needed from you | Open the store with the Neo4j release that produced it (newer than 2025.08.0), or re-load the original dump into a matching version. Then set `NEO4J_URI=bolt://localhost:7687`, `NEO4J_AUTH_MODE=none` (or enable auth) and RepoLens' Schema Explorer / Compatibility report will map the real parser schema. |

Because the existing parser graph could not be opened, the schema adapter was built to discover schemas dynamically and was verified against a
**synthetic fixture graph** shaped like the brief's parser schema (Project, Directory, File, ClassLike, Method, APIEndpoint, Namespace, DbContext;
HAS_FILE, HAS_TARGET, …) in a **disposable** test instance.

Disposable test instance (never your data): same binaries, `NEO4J_CONF` → scratch config, data in the session scratchpad, `127.0.0.1:7688`,
auth enabled (`neo4j` / `repolens-test-pw`).

## What was built

| Area | Implementation | Files |
|---|---|---|
| Connection | env-first config (`NEO4J_URI/USERNAME/PASSWORD/DATABASE/AUTH_MODE`), masked URI, password memory-only, health/version/database discovery, typed diagnostics (auth, unreachable, DB offline, newer-store hint, unauthenticated-server warning) | `backend/app/graph/connection.py` |
| Read-only Cypher | 3 layers: server `EXPLAIN` query-type must be `r` (rejects writes, schema, admin commands, side-effect procedures); READ access-mode transaction; timeout + result limit; one statement only | `backend/app/graph/readonly.py` |
| Schema explorer + adapter | labels/types/props/constraints/indexes/counts; versioned concept registry (v1.0) mapping e.g. `ClassLike→Class`, `DbContext→Database`; unknown labels preserved; identity keys; duplicate candidates; relationship meaning reported from observed patterns (e.g. HAS_TARGET), never assumed | `backend/app/graph/schema.py` |
| Graph browser | label/name/path/project search, bounded expand (depth ≤ 3, direction, type), node inspector with in/out counts | `backend/app/graph/explore.py` |
| Sync (import) | stable `repolens_id`, `RepoLens` label + `repolens_project` namespace, `repolens_concept` property, label reuse from the existing schema, batched idempotent MERGE, uniqueness constraint + index, dry-run plan with conflicts (same-path existing nodes, label reuse, other projects), token confirmation, writes disabled by default, background job with progress, file-change report, stale cleanup limited to own nodes not linked to foreign nodes | `backend/app/graph/sync.py` |
| Knowledge graph entities/relations | Project, Directory, File(+Test), Module, Class, Interface, Method, APIEndpoint, Database, AuthPolicy; HAS_FILE, CONTAINS, IMPORTS, CALLS (Python AST), EXPOSES, CONSUMES (frontend URL → endpoint, inferred), DEPENDS_ON, AUTHORIZES (inferred), TESTS (inferred). Each relationship: evidence file, line, extraction method, confidence, verification status, snapshot, timestamp | `sync.build` |
| Query services | 15 parameterized, depth-bounded templates: overview, module deps, class/method, endpoints, frontend↔backend, service deps, DB lineage, auth, tests, cycles, impact, shortest path, dependency chain, endpoint callers, table access | `backend/app/graph/queries.py` |
| Graph AI assistant | question → approved template (no generated Cypher) → bounded evidence → mock answer or Fable; migration questions answered from Migration Studio | `backend/app/graph/ask.py` |
| Migration Studio | legacy/target registration with baseline snapshots; candidates from name, route/contract, DTO and dependency-neighbourhood similarity (different HTTP methods never match); statuses NOT_STARTED…NOT_MIGRATING; accept/reject/manual map/status/notes/evidence with history; VERIFIED requires a note; re-compare keeps engineer decisions and never re-suggests rejected pairs; coverage, target-only, unresolved dependencies | `backend/app/migration.py` |
| Parity analyzer | per API: method, route, request/response DTO, auth, data stores, related tests → MATCHED / PARTIALLY_MATCHED / MISSING_IN_TARGET / TARGET_ONLY / NEEDS_MANUAL_REVIEW, each with evidence; explicitly "static evidence, not behaviour" | `migration.parity` |
| Reports | 9 reports (component mapping, API/DB coverage, workflow parity, dependency status, unmapped legacy, unresolved target, verification, readiness) as Markdown and CSV | `migration.report` |
| API | `/api/neo4j/*`, `/api/projects/{id}/graph-sync*`, `/api/projects/{id}/graph-ask`, `/api/migrations*` with typed error envelope | `backend/app/graph_routes.py` |
| Frontend | Sidebar groups Knowledge Graph + Migration: Neo4j Connection, Schema Explorer (+compatibility), Graph Browser, Cypher Workspace (table/graph, saved queries, history, duration/count, Ctrl+Enter), Graph Sync & Views (dry run → confirm → progress; 14 graph modes), Migration Studio (mappings, legacy→target graph, parity, gaps, reports); Ask Your Code "Graph mode" | `frontend/src/pages/Neo4j.tsx`, `GraphSync.tsx`, `Migration.tsx`, `apiGraph.ts`, `lib/neo.ts` |

Storage note: RepoLens keeps operational metadata in JSON files (`backend/data/…`), as decided in V1/V2, not SQLite; graph data lives only
in Neo4j (no duplicate graph store). Migration mappings live with the migration metadata so Migration Studio also works when Neo4j is down.

## Verification (all run in this session)

| Suite | Result |
|---|---|
| Backend `pytest` (with `NEO4J_TEST_URI` → disposable instance) | **33 passed**: 23 existing + 6 Neo4j + 4 Migration |
| Neo4j tests cover | status/version/databases, auth failure, unreachable, not configured, 9 write/schema/admin/multi-statement attacks rejected with zero writes, result limit, timeout, adapter mapping/preservation/duplicates/HAS_TARGET patterns, writes-disabled gate, wrong token, idempotent re-sync (0 created), parser nodes untouched, 2-project isolation (no cross edges), incremental removal, all 14 templates, graph Q&A routing, HTTP routes |
| `ruff check` + `ruff format --check` | clean |
| Frontend `tsc` (strict + unused), `vitest`, `vite build` | clean, 5/5, built |
| Browser E2E (`npm run e2e`, isolated stack, Neo4j absent) | **59/59** incl. all six new pages and "Neo4j unavailable, app keeps working" |
| Live (isolated stack + disposable Neo4j) | 2 repos synced (68 nodes / 132 rels each), migration created (31 candidates, 0 auto-verified), graph Q&A answered DB-lineage from Neo4j |

Run the graph tests yourself against a disposable database only:

```powershell
cd repolens\backend
$env:NEO4J_TEST_URI = "bolt://127.0.0.1:7688"; $env:NEO4J_TEST_PASSWORD = "<test password>"
.\.venv\Scripts\python.exe -m pytest -q
```

The suite refuses to wipe a database that is neither empty nor carries its own test marker.

## Not done / limitations

- Real parser schema not inspected (store needs a newer Neo4j; see Phase 0).
- Tables are extracted from SQL string literals in data-access files (`Table` nodes, `READS_FROM`/`WRITES_TO`, all *inferred*; also in Migration Studio as `table` entities and DB coverage). Stored procedures and DTO fields are not extracted yet; ORM-only access (no SQL literals) shows as `DEPENDS_ON` on the data store.
- Saved graph views are not separate objects (saved Cypher queries cover it); Cypher editor has no syntax highlighting.
- Migration mappings are not yet written into Neo4j as `MigrationMapping`/`MAPS_TO` nodes (they live in Migration Studio's store).
- Parity compares static evidence only; behaviour must be verified by engineers (enforced: VERIFIED needs a note).

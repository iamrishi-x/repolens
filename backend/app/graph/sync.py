"""Repository analysis -> Neo4j synchronization (idempotent, namespaced, non-destructive).

Rules:
- Every RepoLens node has the label `RepoLens` and a stable `repolens_id` = "<project>:<kind>:<key>"; MERGE uses that
  key (unique constraint), so re-imports never duplicate. Relationships MERGE on (source, type, target).
- Concept labels reuse the existing graph's naming (e.g. ClassLike for Class) but RepoLens never MERGEs onto, edits or
  deletes nodes it did not create. Other projects' nodes are untouched (everything is filtered by repolens_project).
- Writes need: neo4j_allow_writes enabled, a dry-run plan, and the plan's confirmation token.
- Stale cleanup only removes this project's RepoLens nodes/relationships from older snapshots, and never a node that
  something outside RepoLens links to (those are flagged repolens_stale instead).
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import threading
import time

import neo4j
from neo4j import WRITE_ACCESS

from .. import store
from .connection import GraphError, classify, database, driver, masked_uri, settings
from .readonly import quote_name
from .schema import REPOLENS_LABEL, compatibility, internal_read, preferred_label

BATCH = 1000
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def _rid(pid: str, kind: str, key: str) -> str:
    return f"{pid}:{kind}:{key}"


def build(pid: str, project: dict) -> tuple[list[dict], list[dict]]:
    """Nodes [{id, concept, extra_labels, props}] and relationships [{s, t, type, props}] from a persisted analysis."""
    a = project["analysis"]
    snap = project.get("analysis_id", "")
    nodes: dict[str, dict] = {}
    rels: dict[tuple, dict] = {}

    def node(kind, key, concept, props, extra=()):
        rid = _rid(pid, kind, key)
        nodes.setdefault(rid, {"id": rid, "concept": concept, "extra": list(extra), "props": {"name": props.get("name") or key, **props}})
        return rid

    def rel(s, t, rtype, **props):
        if s in nodes and t in nodes and s != t:
            props.setdefault("confidence", "confirmed")
            props.setdefault("verification", "unverified")
            rels.setdefault((s, rtype, t), {"s": s, "t": t, "type": rtype, "props": props})

    proj = node("project", "root", "Project", {"name": project["name"], "path": project["root_path"]})
    files = {f["path"]: f for f in project["files"]}
    for m in a["modules"]:
        mid = node(
            "module",
            m["path"],
            "Module",
            {
                "name": m["name"],
                "path": m["path"],
                "kind": m["kind"],
                "kind_confidence": m["kind_confidence"],
                "kind_evidence": m["kind_evidence"],
            },
        )
        rel(proj, mid, "CONTAINS", method="filesystem", evidence="module folder")
    for f in project["files"]:
        d = posixpath.dirname(f["path"])
        parent = proj
        if d:
            parts = d.split("/")
            for i in range(1, len(parts) + 1):
                sub = "/".join(parts[:i])
                did = node("dir", sub, "Directory", {"name": parts[i - 1], "path": sub})
                rel(parent, did, "CONTAINS", method="filesystem", evidence="directory structure")
                parent = did
        is_test = any(r["role"] == "test" for r in f.get("roles", []))
        roles = sorted({r["role"] for r in f.get("roles", [])})
        fid = node(
            "file",
            f["path"],
            "File",
            {
                "name": f["path"].rsplit("/", 1)[-1],
                "path": f["path"],
                "language": f.get("language"),
                "lines": f.get("lines", 0),
                "roles": roles,
                "skipped": f.get("skipped"),
            },
            extra=["Test"] if is_test else [],
        )
        rel(proj, fid, "HAS_FILE", method="filesystem", evidence=f["path"])  # same relationship name existing parsers use
        rel(parent, fid, "CONTAINS", method="filesystem", evidence="directory structure")
        mod = next(
            (
                m["path"]
                for m in sorted(a["modules"], key=lambda m: -len(m["path"]))
                if f["path"] == m["path"] or f["path"].startswith(m["path"] + "/")
            ),
            None,
        )
        if mod:
            rel(_rid(pid, "module", mod), fid, "CONTAINS", method="filesystem", evidence="module folder")
        for s in f.get("symbols", []):
            concept = "Class" if s["kind"] == "class" else "Interface" if s["kind"] == "type" else "Method"
            sid = node(
                "symbol",
                f"{f['path']}::{s['name']}",
                concept,
                {
                    "name": s["name"].split(".")[-1],
                    "fullName": s["name"],
                    "path": f["path"],
                    "line_start": s["line"],
                    "line_end": s.get("end_line"),
                    "kind": s["kind"],
                    "extraction": f.get("symbol_method"),
                },
            )
            owner = s["name"].rsplit(".", 1)[0] if "." in s["name"] else None
            if owner and _rid(pid, "symbol", f"{f['path']}::{owner}") in nodes:
                rel(
                    _rid(pid, "symbol", f"{f['path']}::{owner}"),
                    sid,
                    "CONTAINS",
                    method=f.get("symbol_method") or "regex",
                    evidence_file=f["path"],
                    line_start=s["line"],
                )
            else:
                rel(fid, sid, "CONTAINS", method=f.get("symbol_method") or "regex", evidence_file=f["path"], line_start=s["line"])
    for e in a["endpoints"]:
        eid = node(
            "endpoint",
            e["id"].split(":", 1)[1],
            "APIEndpoint",
            {
                "name": f"{e['method']} {e['path']}",
                "method": e["method"],
                "route": e["path"],
                "path": e["file"],
                "line_start": e["line"],
                "handler": e.get("handler"),
                "request": e.get("request"),
                "response": e.get("response"),
                "auth": e.get("auth"),
                "extraction": e.get("handler_method") or e["evidence"],
            },
        )
        handler = _rid(pid, "symbol", f"{e['file']}::{e.get('handler')}")
        src = handler if handler in nodes else _rid(pid, "file", e["file"])
        rel(src, eid, "EXPOSES", method=e["evidence"], evidence_file=e["file"], line_start=e["line"])
        if e.get("auth"):
            pol = node("auth", e["auth"], "AuthPolicy", {"name": e["auth"][:120], "expression": e["auth"]})
            rel(
                pol,
                eid,
                "AUTHORIZES",
                method="pattern",
                confidence="inferred",
                evidence_file=e["file"],
                line_start=e["line"],
                evidence=f"auth hint '{e['auth'][:80]}'",
            )
    for d in a["databases"]:
        dbid = node("database", d["tech"], "Database", {"name": d["tech"], "technology": d["tech"]})
        for p in d["files"]:
            rel(
                _rid(pid, "file", p),
                dbid,
                "DEPENDS_ON",
                method="import",
                evidence_file=p,
                evidence=f"imports {d['tech']} (read/write direction not determined)",
            )
    for f in project["files"]:  # tables named in SQL string literals of data-access code (inferred)
        for s in f.get("sql", []):
            tid = node("table", s["table"], "Table", {"name": s["table"], "extraction": "sql-literal"})
            rel(
                _rid(pid, "file", f["path"]),
                tid,
                "READS_FROM" if s["op"] == "read" else "WRITES_TO",
                method="sql-literal",
                confidence="inferred",
                evidence_file=f["path"],
                line_start=s["line"],
                evidence=f"SQL string literal at line {s['line']}",
            )
            for tech in f.get("db", []):
                rel(
                    _rid(pid, "database", tech),
                    tid,
                    "CONTAINS",
                    method="sql-literal",
                    confidence="inferred",
                    evidence_file=f["path"],
                    evidence=f"{f['path']} uses {tech} and names table {s['table']}",
                )
    for imp in a["file_imports"]:
        src = _rid(pid, "file", imp["from"])
        tgt = _rid(pid, "file", imp["to"]) if imp["to"] in files else _rid(pid, "dir", imp["to"])
        is_test = any(r["role"] == "test" for r in files.get(imp["from"], {}).get("roles", []))
        rel(src, tgt, "IMPORTS", method="import", confidence=imp["confidence"], evidence_file=imp["from"])
        if is_test:
            rel(
                src,
                tgt,
                "TESTS",
                method="test-import",
                confidence="inferred",
                evidence_file=imp["from"],
                evidence="test file imports the target",
            )
    for c in a.get("calls", []):
        rel(
            _rid(pid, "symbol", c["from"]),
            _rid(pid, "symbol", c["to"]),
            "CALLS",
            method="python-ast",
            evidence_file=c["from"].split("::")[0],
            line_start=c["line"],
        )
    eps_by_path = {}
    for e in a["endpoints"]:
        eps_by_path.setdefault(e["path"].rstrip("/") or "/", []).append(e)
    for f in project["files"]:
        for url in f.get("http_calls", []):
            path = url.split("?")[0].rstrip("/") or "/"
            for e in eps_by_path.get(path, []):
                rel(
                    _rid(pid, "file", f["path"]),
                    _rid(pid, "endpoint", e["id"].split(":", 1)[1]),
                    "CONSUMES",
                    method="url-literal-match",
                    confidence="inferred",
                    evidence_file=f["path"],
                    evidence=f"calls '{url}'",
                )
    for r in a["relationships"]:
        if r["type"] == "imports":
            rel(
                _rid(pid, "module", r["from"]),
                _rid(pid, "module", r["to"]),
                "DEPENDS_ON",
                method="import",
                confidence=r["confidence"],
                evidence="; ".join(r["evidence"][:2]),
                count=r["count"],
            )
    for n in nodes.values():
        n["props"] = {k: v for k, v in n["props"].items() if v not in (None, [], "")}
        n["props"]["repolens_project"] = pid
        n["props"]["repolens_concept"] = n["concept"]  # label-independent: the adapter may reuse an existing label name
        n["props"]["repolens_snapshot"] = snap
    for r in rels.values():
        r["props"] = {k: v for k, v in r["props"].items() if v is not None}
        r["props"]["repolens_project"] = pid
        r["props"]["repolens_snapshot"] = snap
    return list(nodes.values()), list(rels.values())


def _state_path(pid: str):
    return store.PROJECTS_DIR / pid / "graph_sync.json"


def last_sync(pid: str) -> dict | None:
    try:
        return json.loads(_state_path(pid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def plan(pid: str, db: str | None = None) -> dict:
    """Dry run: what would be written, where, and what already exists. Writes nothing."""
    project = store.get_analysis(pid)
    nodes, rels = build(pid, project)
    s = settings()
    target_db = database(db) or "(server default)"
    compat = compatibility(db)
    existing_labels = [x["label"] for x in compat["labels"]]
    label_map = {c: preferred_label(c, existing_labels) for c in sorted({n["concept"] for n in nodes})}
    by_label: dict[str, int] = {}
    for n in nodes:
        by_label[label_map[n["concept"]]] = by_label.get(label_map[n["concept"]], 0) + 1
    by_type: dict[str, int] = {}
    for r in rels:
        by_type[r["type"]] = by_type.get(r["type"], 0) + 1
    paths = [n["props"]["path"] for n in nodes if n["concept"] == "File"][:500]
    overlap = (
        internal_read(
            f"MATCH (n) WHERE NOT n:{REPOLENS_LABEL} AND (n.path IN $paths OR n.filePath IN $paths) "
            "RETURN labels(n) AS labels, count(*) AS c LIMIT 20",
            {"paths": paths},
            db=db,
        )
        if paths
        else []
    )
    mine = internal_read(f"MATCH (n:{REPOLENS_LABEL}) WHERE n.repolens_project = $p RETURN count(n) AS c", {"p": pid}, db=db)[0]["c"]
    others = internal_read(
        f"MATCH (n:{REPOLENS_LABEL}) WHERE n.repolens_project <> $p RETURN n.repolens_project AS project, count(*) AS c", {"p": pid}, db=db
    )
    constraint_exists = any(
        c.get("labelsOrTypes") == [REPOLENS_LABEL] and c.get("properties") == ["repolens_id"]
        for c in internal_read("SHOW CONSTRAINTS YIELD labelsOrTypes, properties RETURN labelsOrTypes, properties", db=db)
    )
    token = hashlib.sha256(json.dumps([pid, project.get("analysis_id"), s["uri"], target_db, len(nodes), len(rels)]).encode()).hexdigest()[
        :16
    ]
    conflicts = []
    if overlap:
        conflicts.append(
            {
                "kind": "existing_nodes_same_path",
                "detail": overlap,
                "resolution": "Not merged. RepoLens keeps its own namespaced nodes; existing nodes stay untouched.",
            }
        )
    reused = {c: lbl for c, lbl in label_map.items() if lbl != c}
    if reused:
        conflicts.append(
            {
                "kind": "label_reuse",
                "detail": reused,
                "resolution": "RepoLens nodes use the existing label names, distinguished by the RepoLens label and repolens_project.",
            }
        )
    return {
        "token": token,
        "project": pid,
        "snapshot": project.get("analysis_id"),
        "target": {"uri": masked_uri(s["uri"]), "database": target_db},
        "writes_enabled": s["allow_writes"],
        "existing_schema": compat["summary"] | {"totals": compat["totals"]},
        "scope": {"nodes": len(nodes), "relationships": len(rels), "by_label": by_label, "by_type": by_type},
        "schema_changes": (
            []
            if constraint_exists
            else [
                f"CREATE CONSTRAINT repolens_id IF NOT EXISTS FOR (n:{REPOLENS_LABEL}) REQUIRE n.repolens_id IS UNIQUE",
                f"CREATE INDEX repolens_concept IF NOT EXISTS FOR (n:{REPOLENS_LABEL}) ON (n.repolens_project, n.repolens_concept)",
            ]
        ),
        "existing_repolens_nodes": {"this_project": mine, "other_projects": others},
        "conflicts": conflicts,
        "label_map": label_map,
        "previous_sync": last_sync(pid),
    }


def start(pid: str, token: str, db: str | None = None) -> dict:
    s = settings()
    if not s["allow_writes"]:
        raise GraphError(
            "writes_disabled", "Graph writes are disabled. Enable 'Allow RepoLens to write to this database' in Neo4j → Connection first."
        )
    p = plan(pid, db)
    if token != p["token"]:
        raise GraphError(
            "confirmation_required", "Review the current dry-run plan and confirm it (the plan changed or the token is wrong)."
        )
    with _lock:
        if _jobs.get(pid, {}).get("status") == "running":
            raise GraphError("confirmation_required", "A graph sync is already running for this project.")
        _jobs[pid] = {"status": "running", "percent": 0, "stage": "starting", "started_at": store.now()}
    threading.Thread(target=_run, args=(pid, p, db), daemon=True, name=f"graph-sync-{pid}").start()
    return dict(_jobs[pid])


def progress(pid: str) -> dict:
    return dict(_jobs.get(pid) or {"status": "idle", "last": last_sync(pid)})


def _batches(items, size=BATCH):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _run(pid: str, p: dict, db: str | None) -> None:
    job = _jobs[pid]
    try:
        job.update(
            report=run_sync(pid, p, db, lambda stage, pct: job.update(stage=stage, percent=pct)),
            status="completed",
            percent=100,
            finished_at=store.now(),
        )
    except Exception as e:  # noqa: BLE001 - surfaced in progress
        job.update(status="failed", error=str(classify(e)), finished_at=store.now())


def run_sync(pid: str, p: dict, db: str | None, report=lambda *a: None) -> dict:
    project = store.get_analysis(pid)
    snap = project.get("analysis_id", "")
    nodes, rels = build(pid, project)
    label_map = p["label_map"]
    counters: dict[str, int] = {}
    started = time.perf_counter()

    def add(summary):
        c = summary.counters
        for k in (
            "nodes_created",
            "nodes_deleted",
            "relationships_created",
            "relationships_deleted",
            "properties_set",
            "labels_added",
            "constraints_added",
        ):
            counters[k] = counters.get(k, 0) + getattr(c, k)

    try:
        with driver().session(database=database(db), default_access_mode=WRITE_ACCESS) as session:
            for stmt in p["schema_changes"]:
                add(session.run(stmt).consume())
            groups: dict[tuple, list] = {}
            for n in nodes:
                labels = (label_map.get(n["concept"], n["concept"]), *n["extra"])
                groups.setdefault(labels, []).append({"id": n["id"], "props": n["props"]})
            done, total = 0, len(nodes) + len(rels)
            for labels, rows in groups.items():
                set_labels = "".join(f":{quote_name(lbl)}" for lbl in labels)
                cypher = (
                    f"UNWIND $rows AS row MERGE (n:{REPOLENS_LABEL} {{repolens_id: row.id}}) "
                    f"SET n{set_labels}, n += row.props, n.repolens_updated = datetime(), n.repolens_stale = null"
                )
                for batch in _batches(rows):
                    add(session.execute_write(lambda tx, c=cypher, b=batch: tx.run(c, rows=b).consume()))
                    done += len(batch)
                    report("nodes", int(80 * done / max(total, 1)))
            by_type: dict[str, list] = {}
            for r in rels:
                by_type.setdefault(r["type"], []).append({"s": r["s"], "t": r["t"], "props": r["props"]})
            for rtype, rows in by_type.items():
                cypher = (
                    f"UNWIND $rows AS row MATCH (a:{REPOLENS_LABEL} {{repolens_id: row.s}}) "
                    f"MATCH (b:{REPOLENS_LABEL} {{repolens_id: row.t}}) "
                    f"MERGE (a)-[r:{quote_name(rtype)}]->(b) SET r += row.props, r.updated_at = datetime()"
                )
                for batch in _batches(rows):
                    add(session.execute_write(lambda tx, c=cypher, b=batch: tx.run(c, rows=b).consume()))
                    done += len(batch)
                    report("relationships", int(80 * done / max(total, 1)))
            report("cleanup", 90)
            # incremental: remove only this project's RepoLens data that the new snapshot no longer contains
            add(
                session.execute_write(
                    lambda tx: tx.run(
                        f"MATCH (:{REPOLENS_LABEL} {{repolens_project: $p}})-[r]->(:{REPOLENS_LABEL}) "
                        "WHERE r.repolens_project = $p AND r.repolens_snapshot <> $snap DELETE r",
                        p=pid,
                        snap=snap,
                    ).consume()
                )
            )
            add(
                session.execute_write(
                    lambda tx: tx.run(
                        f"MATCH (n:{REPOLENS_LABEL} {{repolens_project: $p}}) WHERE n.repolens_snapshot <> $snap "
                        f"AND NOT EXISTS {{ (n)--(x) WHERE NOT x:{REPOLENS_LABEL} }} DETACH DELETE n",
                        p=pid,
                        snap=snap,
                    ).consume()
                )
            )
            flagged = session.execute_write(
                lambda tx: tx.run(
                    f"MATCH (n:{REPOLENS_LABEL} {{repolens_project: $p}}) WHERE n.repolens_snapshot <> $snap "
                    "SET n.repolens_stale = true RETURN count(n) AS c",
                    p=pid,
                    snap=snap,
                ).single()["c"]
            )
    except Exception as e:  # noqa: BLE001
        raise classify(e) from e

    previous = last_sync(pid)
    manifest = {f["path"]: [f.get("size", 0), f.get("lines", 0)] for f in project["files"]}
    old = (previous or {}).get("manifest", {})
    changes = (
        {
            "added_files": sorted(set(manifest) - set(old))[:200],
            "removed_files": sorted(set(old) - set(manifest))[:200],
            "changed_files": sorted(k for k in set(manifest) & set(old) if manifest[k] != old[k])[:200],
        }
        if previous
        else None
    )
    result = {
        "snapshot": snap,
        "synced_at": store.now(),
        "target": p["target"],
        "nodes": len(nodes),
        "relationships": len(rels),
        "counters": counters,
        "stale_flagged": flagged,
        "duration_ms": round((time.perf_counter() - started) * 1000),
        "file_changes": changes,
    }
    state = {**result, "manifest": manifest}
    _state_path(pid).write_text(json.dumps(state), encoding="utf-8")
    store.add_activity(
        pid,
        "graph",
        f"Synced {len(nodes):,} nodes / {len(rels):,} relationships to Neo4j "
        f"(+{counters.get('nodes_created', 0)} nodes, -{counters.get('nodes_deleted', 0)})",
    )
    return result


__all__ = ["build", "plan", "start", "progress", "run_sync", "last_sync", "neo4j"]

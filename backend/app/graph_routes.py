"""V3 API: Neo4j knowledge graph (read-only explorer, schema adapter, sync, queries, graph Q&A) and Migration Studio."""

from __future__ import annotations

import json
import re
import threading
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import ai, config, migration, store
from .graph import ask as graph_ask
from .graph import connection as gconn
from .graph import explore as gexplore
from .graph import queries as gqueries
from .graph import readonly as gro
from .graph import schema as gschema
from .graph import sync as gsync

router = APIRouter()
GRAPH_STATUS = {
    "not_configured": 400,
    "invalid_query": 400,
    "auth": 502,
    "unavailable": 503,
    "database_unavailable": 503,
    "timeout": 504,
    "read_only_violation": 403,
    "writes_disabled": 403,
    "confirmation_required": 409,
    "not_found": 404,
}


def _analysed(pid: str) -> None:
    if not store.get_project(pid).get("analysis_id"):
        raise HTTPException(404, "This project has not been analyzed yet. Run an analysis first.")


# ---- connection, schema, browser ---------------------------------------------------------------


@router.get("/api/neo4j/status")
def neo4j_status():
    return gconn.status()


class Neo4jConfig(BaseModel):
    uri: str | None = Field(default=None, max_length=500)
    username: str | None = Field(default=None, max_length=200)
    database: str | None = Field(default=None, max_length=200)
    auth_mode: Literal["basic", "none"] | None = None
    allow_writes: bool | None = None
    password: str | None = Field(default=None, max_length=500)  # memory only, never stored or returned
    clear_password: bool = False


@router.put("/api/neo4j/config")
def neo4j_config(req: Neo4jConfig):
    changes = {
        k: v
        for k, v in {
            "neo4j_uri": req.uri,
            "neo4j_username": req.username,
            "neo4j_database": req.database,
            "neo4j_auth_mode": req.auth_mode,
            "neo4j_allow_writes": req.allow_writes,
        }.items()
        if v is not None
    }
    try:
        config.save_settings(changes)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if req.clear_password:
        gconn.set_session_password(None)
    elif req.password:
        gconn.set_session_password(req.password)
    gconn.reset()
    return gconn.status()


@router.post("/api/neo4j/reconnect")
def neo4j_reconnect():
    gconn.reset()
    return gconn.status()


@router.get("/api/neo4j/schema")
def neo4j_schema(db: str = ""):
    return gschema.inspect(db or None)


@router.get("/api/neo4j/compatibility")
def neo4j_compatibility(db: str = ""):
    return gschema.compatibility(db or None)


@router.get("/api/neo4j/search")
def neo4j_search(q: str = "", label: str = "", project: str = "", limit: int = 50, db: str = ""):
    return gexplore.search(q, label or None, project or None, limit, db or None)


@router.get("/api/neo4j/node")
def neo4j_node(id: str, db: str = ""):  # noqa: A002 - element ids are opaque strings
    return gexplore.node(id, db or None)


@router.get("/api/neo4j/expand")
def neo4j_expand(
    id: str,
    depth: int = 1,
    direction: Literal["in", "out", "both"] = "both",
    rel_type: str = "",  # noqa: A002
    limit: int = 100,
    db: str = "",
):
    return gexplore.expand(id, depth, direction, rel_type or None, limit, db or None)


# ---- Cypher workspace --------------------------------------------------------------------------

_q_lock = threading.Lock()


def _history_file():
    return config.DATA_DIR / "neo4j_history.json"


def _saved_file():
    return config.DATA_DIR / "neo4j_saved_queries.json"


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


class CypherRequest(BaseModel):
    cypher: str = Field(min_length=1, max_length=20000)
    params: dict = {}
    limit: int = Field(default=200, ge=1, le=2000)
    timeout: float = Field(default=15, ge=1, le=60)
    db: str = ""


@router.post("/api/neo4j/query")
def neo4j_query(req: CypherRequest):
    entry = {"at": store.now(), "cypher": req.cypher[:5000], "db": req.db}
    try:
        result = gro.run_read(req.cypher, req.params, req.db or None, req.limit, req.timeout)
        entry |= {"ok": True, "count": result["count"], "duration_ms": result["duration_ms"]}
        return result
    except gconn.GraphError as e:
        entry |= {"ok": False, "error": e.code}
        raise
    finally:
        with _q_lock:
            _write_json(_history_file(), ([entry] + _read_json(_history_file(), []))[:100])


@router.get("/api/neo4j/history")
def neo4j_history():
    return _read_json(_history_file(), [])


class SavedQuery(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    cypher: str = Field(min_length=1, max_length=20000)


@router.get("/api/neo4j/saved-queries")
def neo4j_saved():
    return _read_json(_saved_file(), [])


@router.post("/api/neo4j/saved-queries")
def neo4j_save_query(req: SavedQuery):
    with _q_lock:
        items = [q for q in _read_json(_saved_file(), []) if q["name"] != req.name]
        items.insert(0, {"name": req.name, "cypher": req.cypher, "saved_at": store.now()})
        _write_json(_saved_file(), items[:200])
    return items


@router.delete("/api/neo4j/saved-queries/{name}")
def neo4j_delete_query(name: str):
    with _q_lock:
        items = [q for q in _read_json(_saved_file(), []) if q["name"] != name]
        _write_json(_saved_file(), items)
    return items


@router.get("/api/neo4j/templates")
def neo4j_templates():
    return gqueries.list_templates()


class TemplateRequest(BaseModel):
    project: str = Field(min_length=12, max_length=12)
    params: dict = {}
    limit: int = Field(default=100, ge=1, le=500)


@router.post("/api/neo4j/templates/{key}")
def neo4j_template(key: str, req: TemplateRequest):
    store.get_project(req.project)
    return gqueries.run_template(key, req.project, req.params, req.limit)


# ---- sync and graph Q&A ------------------------------------------------------------------------


@router.get("/api/projects/{pid}/graph-sync/plan")
def graph_sync_plan(pid: str, db: str = ""):
    _analysed(pid)
    return gsync.plan(pid, db or None)


class SyncRequest(BaseModel):
    token: str = Field(min_length=8, max_length=64)
    db: str = ""


@router.post("/api/projects/{pid}/graph-sync", status_code=202)
def graph_sync(pid: str, req: SyncRequest):
    _analysed(pid)
    return gsync.start(pid, req.token, req.db or None)


@router.get("/api/projects/{pid}/graph-sync/progress")
def graph_sync_progress(pid: str):
    store.get_project(pid)
    return gsync.progress(pid)


class GraphAsk(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    migration_id: str | None = None
    provider: Literal["auto", "fable", "mock"] = "auto"


@router.post("/api/projects/{pid}/graph-ask")
def graph_ask_route(pid: str, req: GraphAsk):
    store.get_project(pid)
    return graph_ask.answer(pid, req.question, ai.get_provider(None if req.provider == "auto" else req.provider), req.migration_id)


# ---- Migration Studio --------------------------------------------------------------------------


class MigrationCreate(BaseModel):
    name: str = Field(default="", max_length=200)
    legacy_project: str = Field(min_length=12, max_length=12)
    target_project: str = Field(min_length=12, max_length=12)
    source_tech: str = Field(default="", max_length=120)
    target_tech: str = Field(default="", max_length=120)


@router.get("/api/migrations")
def migrations_list():
    return migration.list_all()


@router.get("/api/migrations-meta")
def migrations_meta():
    return {"statuses": migration.STATUSES, "parity": migration.PARITY, "reports": migration.REPORTS}


@router.post("/api/migrations", status_code=201)
def migrations_create(req: MigrationCreate):
    return migration.create(req.name, req.legacy_project, req.target_project, req.source_tech, req.target_tech)


@router.get("/api/migrations/{mid}")
def migrations_get(mid: str):
    return migration.details(mid)


@router.delete("/api/migrations/{mid}")
def migrations_delete(mid: str):
    path = migration._path(mid)
    if path.exists():
        path.unlink()  # migration metadata only; repositories and analyses are untouched
    return {"deleted": mid}


@router.post("/api/migrations/{mid}/analyze")
def migrations_analyze(mid: str):
    with migration._lock:
        migration.save(migration.analyze(migration.load(mid)))
    return migration.details(mid)


class MappingAction(BaseModel):
    legacy: str = Field(min_length=1, max_length=2000)
    action: Literal["accept", "reject", "map", "status", "note"]
    target: str | None = Field(default=None, max_length=2000)
    status: str | None = None
    note: str = Field(default="", max_length=4000)
    evidence: str | None = Field(default=None, max_length=500)


@router.post("/api/migrations/{mid}/mappings")
def migrations_act(mid: str, req: MappingAction):
    migration.act(mid, req.legacy, req.action, req.target, req.note, req.status, req.evidence)
    return migration.details(mid)


@router.get("/api/migrations/{mid}/parity")
def migrations_parity(mid: str):
    return migration.parity(mid)


@router.get("/api/migrations/{mid}/reports/{kind}")
def migrations_report(mid: str, kind: str, format: Literal["md", "csv"] = "md"):  # noqa: A002
    body, media = migration.report(mid, kind, format)
    safe = re.sub(r"[^\w.-]", "_", f"{migration.load(mid)['name']}-{kind}")
    return Response(body, media_type=f"{media}; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{safe}.{format}"'})

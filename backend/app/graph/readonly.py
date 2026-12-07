"""Read-only Cypher execution with layered enforcement (not keyword filtering):

1. The server classifies the statement: EXPLAIN must report query type "r" (read only). Writes ("w"/"rw"),
   schema changes ("s") and administration commands (which cannot be EXPLAINed) are rejected before running.
2. The statement then runs in a READ access-mode transaction, so the server itself refuses any write.
3. A transaction timeout and a hard result limit bound every query.
Database permissions remain the primary boundary: point RepoLens at a read-only user where possible.
"""

from __future__ import annotations

import time
from datetime import date, datetime, time as dtime

import neo4j
from neo4j import READ_ACCESS, Query
from neo4j.graph import Node, Path, Relationship
from neo4j.time import Date, DateTime, Duration, Time

from .connection import GraphError, classify, database, driver

DEFAULT_LIMIT, MAX_LIMIT = 200, 2000
DEFAULT_TIMEOUT, MAX_TIMEOUT = 15.0, 60.0
MAX_TEXT = 2000


def _value(v, graph: dict):
    if isinstance(v, Node):
        node = {"_kind": "node", "id": v.element_id, "labels": sorted(v.labels), "properties": _props(v)}
        graph["nodes"][v.element_id] = node
        return node
    if isinstance(v, Relationship):
        rel = {
            "_kind": "relationship",
            "id": v.element_id,
            "type": v.type,
            "start": v.start_node.element_id,
            "end": v.end_node.element_id,
            "properties": _props(v),
        }
        _value(v.start_node, graph)
        _value(v.end_node, graph)
        graph["relationships"][v.element_id] = rel
        return rel
    if isinstance(v, Path):
        return {"_kind": "path", "nodes": [_value(n, graph) for n in v.nodes], "relationships": [_value(r, graph) for r in v.relationships]}
    if isinstance(v, list):
        return [_value(x, graph) for x in v]
    if isinstance(v, dict):
        return {k: _value(x, graph) for k, x in v.items()}
    if isinstance(v, (Date, DateTime, Time, Duration, date, datetime, dtime)):
        return str(v)
    if isinstance(v, str) and len(v) > MAX_TEXT:
        return v[:MAX_TEXT] + "…"
    if isinstance(v, (bytes, bytearray)):
        return f"<{len(v)} bytes>"
    return v


def _props(entity) -> dict:
    return {k: _value(v, {"nodes": {}, "relationships": {}}) for k, v in dict(entity).items()}


def classify_query(session, cypher: str, params: dict) -> str:
    """Server-side query type via EXPLAIN: 'r', 'rw', 'w', 's' (schema). Administration commands raise."""
    try:
        summary = session.run(Query("EXPLAIN " + cypher, timeout=10), params).consume()
    except neo4j.exceptions.Neo4jError as e:
        if "AccessMode" in (e.code or "") or "Forbidden" in (e.code or ""):
            raise GraphError("read_only_violation", "Statement not allowed in read-only mode.") from e
        if "Syntax" in (e.code or ""):
            raise GraphError("invalid_query", f"Cypher syntax error: {e.message}") from e
        if "UnsupportedAdministrationCommand" in (e.code or "") or "administration" in (e.message or "").lower():
            raise GraphError("read_only_violation", "Administration commands are not allowed.") from e
        raise classify(e) from e
    return summary.query_type or ""


def run_read(
    cypher: str, params: dict | None = None, db: str | None = None, limit: int = DEFAULT_LIMIT, timeout: float = DEFAULT_TIMEOUT
) -> dict:
    cypher = (cypher or "").strip().rstrip(";")
    if not cypher:
        raise GraphError("invalid_query", "Enter a Cypher query.")
    if len(cypher) > 20000:
        raise GraphError("invalid_query", "Query is too long.")
    if ";" in cypher:
        raise GraphError("invalid_query", "Run one statement at a time.")
    limit = max(1, min(int(limit), MAX_LIMIT))
    timeout = max(1.0, min(float(timeout), MAX_TIMEOUT))
    params = params or {}
    started = time.perf_counter()
    try:
        with driver().session(database=database(db), default_access_mode=READ_ACCESS, fetch_size=min(limit + 1, 1000)) as session:
            qtype = classify_query(session, cypher, params)
            if qtype != "r":
                raise GraphError(
                    "read_only_violation",
                    f"Only read-only queries can run here (the server classified this one as '{qtype or 'unknown'}').",
                )

            def work(tx):
                result = tx.run(cypher, params)
                rows, graph, truncated = [], {"nodes": {}, "relationships": {}}, False
                for i, record in enumerate(result):
                    if i >= limit:
                        truncated = True
                        break
                    rows.append({k: _value(v, graph) for k, v in record.items()})
                return result.keys(), rows, graph, truncated

            keys, rows, graph, truncated = session.execute_read(neo4j.unit_of_work(timeout=timeout)(work))
    except GraphError:
        raise
    except Exception as e:  # noqa: BLE001 - mapped to a typed, user-safe error
        raise classify(e) from e
    return {
        "columns": list(keys),
        "rows": rows,
        "graph": {"nodes": list(graph["nodes"].values()), "relationships": list(graph["relationships"].values())},
        "count": len(rows),
        "truncated": truncated,
        "limit": limit,
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }


def quote_name(name: str) -> str:
    """Backtick-quote a label/type/property name (names come from db.labels() etc., never raw user text)."""
    return "`" + name.replace("`", "``") + "`"

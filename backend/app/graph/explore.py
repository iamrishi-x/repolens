"""Graph browser: bounded search and neighbourhood expansion (read-only, parameterized)."""

from __future__ import annotations

from .connection import GraphError
from .readonly import quote_name, run_read
from .schema import internal_read

MAX_DEPTH, MAX_RESULTS = 3, 500


def _labels(db) -> set[str]:
    return {r["label"] for r in internal_read("CALL db.labels() YIELD label RETURN label", db=db)}


def search(q: str = "", label: str | None = None, project: str | None = None, limit: int = 50, db: str | None = None) -> dict:
    limit = max(1, min(limit, MAX_RESULTS))
    if label and label not in _labels(db):  # labels are only ever ones the database reports, then quoted
        raise GraphError("not_found", f"Unknown label: {label}")
    match = f"MATCH (n:{quote_name(label)})" if label else "MATCH (n)"
    cypher = (
        f"{match} WHERE ($q = '' OR any(k IN ['name','fullName','path','filePath','route','qualifiedName'] "
        "WHERE toLower(toString(coalesce(n[k], ''))) CONTAINS $q)) "
        "AND ($project IS NULL OR n.repolens_project = $project OR n.project = $project OR n.projectName = $project) "
        "RETURN n LIMIT $limit"
    )
    return run_read(cypher, {"q": (q or "").lower(), "project": project or None, "limit": limit}, db=db, limit=limit)


def expand(
    node_id: str, depth: int = 1, direction: str = "both", rel_type: str | None = None, limit: int = 100, db: str | None = None
) -> dict:
    depth = max(1, min(int(depth), MAX_DEPTH))  # bounded variable-length pattern, never unbounded
    limit = max(1, min(limit, MAX_RESULTS))
    types = {
        r["relationshipType"] for r in internal_read("CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType", db=db)
    }
    if rel_type and rel_type not in types:
        raise GraphError("not_found", f"Unknown relationship type: {rel_type}")
    rel = f"[:{quote_name(rel_type)}*1..{depth}]" if rel_type else f"[*1..{depth}]"
    pattern = {"out": f"-{rel}->", "in": f"<-{rel}-"}.get(direction, f"-{rel}-")
    cypher = f"MATCH (n) WHERE elementId(n) = $id MATCH p = (n){pattern}(m) RETURN p LIMIT $limit"
    result = run_read(cypher, {"id": node_id, "limit": limit}, db=db, limit=limit)
    if not result["graph"]["nodes"]:
        result = run_read("MATCH (n) WHERE elementId(n) = $id RETURN n", {"id": node_id}, db=db, limit=1)
    return result


def node(node_id: str, db: str | None = None) -> dict:
    res = run_read(
        "MATCH (n) WHERE elementId(n) = $id "
        "OPTIONAL MATCH (n)-[o]->() WITH n, type(o) AS t, count(o) AS c WITH n, collect({type: t, count: c}) AS outgoing "
        "OPTIONAL MATCH (n)<-[i]-() WITH n, outgoing, type(i) AS t, count(i) AS c "
        "RETURN n, outgoing, collect({type: t, count: c}) AS incoming",
        {"id": node_id},
        db=db,
        limit=1,
    )
    if not res["rows"]:
        raise GraphError("not_found", "Node not found.")
    row = res["rows"][0]
    return {"node": row["n"], "outgoing": [x for x in row["outgoing"] if x["type"]], "incoming": [x for x in row["incoming"] if x["type"]]}

"""Reusable, parameterized graph query templates over the RepoLens-imported graph (one project at a time).

Templates match `repolens_concept` (not labels), because the schema adapter may store a concept under an existing
label name (e.g. Database as DbContext). Depths are validated integers inlined into bounded patterns; every other
input is a query parameter.
"""

from __future__ import annotations

from .connection import GraphError
from .readonly import run_read


def _depth(v, default=3, hi=6) -> int:
    try:
        return max(1, min(int(v), hi))
    except (TypeError, ValueError):
        return default


def c(var: str, concept: str) -> str:
    """Node pattern for a RepoLens concept within the current project."""
    return f"({var}:RepoLens {{repolens_project: $project, repolens_concept: '{concept}'}})"


TEMPLATES: dict[str, dict] = {
    "project_overview": {
        "title": "Project exploration",
        "params": [],
        "cypher": lambda p: (
            "MATCH (n:RepoLens {repolens_project: $project}) RETURN n.repolens_concept AS concept, count(*) AS nodes ORDER BY nodes DESC"
        ),
    },
    "module_dependencies": {
        "title": "Module dependency traversal",
        "params": ["depth"],
        "cypher": lambda p: (
            f"MATCH path = {c('a', 'Module')}-[:DEPENDS_ON*1..{_depth(p.get('depth'), 2, 4)}]->(b:RepoLens) RETURN path LIMIT $limit"
        ),
    },
    "class_relationships": {
        "title": "Class and method relationships",
        "params": ["name"],
        "cypher": lambda p: (
            f"MATCH {c('k', 'Class')} WHERE toLower(k.name) CONTAINS toLower($name) "
            "OPTIONAL MATCH m = (k)-[:CONTAINS]->(:RepoLens) OPTIONAL MATCH x = (k)-[:CONTAINS]->(:RepoLens)-[:CALLS]-(:RepoLens) "
            "RETURN k, m, x LIMIT $limit"
        ),
    },
    "api_endpoints": {
        "title": "API endpoint discovery",
        "params": [],
        "cypher": lambda p: (
            f"MATCH {c('e', 'APIEndpoint')} OPTIONAL MATCH h = (src)-[:EXPOSES]->(e) "
            "RETURN e.method AS method, e.route AS route, e.handler AS handler, e.path AS file, e.auth AS auth, h "
            "ORDER BY route LIMIT $limit"
        ),
    },
    "frontend_backend": {
        "title": "Frontend → backend API mapping",
        "params": [],
        "cypher": lambda p: (
            "MATCH path = (f:RepoLens {repolens_project: $project})-[:CONSUMES]->(e:RepoLens)<-[:EXPOSES]-(h) RETURN path LIMIT $limit"
        ),
    },
    "service_dependencies": {
        "title": "Backend service dependency mapping",
        "params": ["depth"],
        "cypher": lambda p: (
            f"MATCH {c('s', 'File')} WHERE 'service' IN s.roles "
            f"MATCH path = (s)-[:IMPORTS*1..{_depth(p.get('depth'), 2, 4)}]->(:RepoLens) RETURN path LIMIT $limit"
        ),
    },
    "database_lineage": {
        "title": "Database lineage (endpoint → … → data store)",
        "params": ["depth"],
        "cypher": lambda p: (
            f"MATCH {c('e', 'APIEndpoint')}<-[:EXPOSES]-(h) "
            f"MATCH path = (h)-[:CONTAINS|CALLS|IMPORTS*0..{_depth(p.get('depth'), 4, 6)}]-(x:RepoLens {{repolens_project: $project}})"
            "-[:DEPENDS_ON|READS_FROM|WRITES_TO]->(d:RepoLens {repolens_project: $project}) "
            "WHERE d.repolens_concept IN ['Database', 'Table'] RETURN e, path LIMIT $limit"
        ),
    },
    "table_access": {
        "title": "Table access (reads / writes, inferred from SQL literals)",
        "params": [],
        "cypher": lambda p: (
            f"MATCH path = (x:RepoLens {{repolens_project: $project}})-[:READS_FROM|WRITES_TO]->{c('t', 'Table')} RETURN path LIMIT $limit"
        ),
    },
    "auth_relationships": {
        "title": "Authentication relationships",
        "params": [],
        "cypher": lambda p: f"MATCH path = {c('a', 'AuthPolicy')}-[:AUTHORIZES]->(e:RepoLens) RETURN path LIMIT $limit",
    },
    "test_traceability": {
        "title": "Test traceability",
        "params": [],
        "cypher": lambda p: "MATCH path = (t:Test:RepoLens {repolens_project: $project})-[:TESTS]->(x) RETURN path LIMIT $limit",
    },
    "circular_dependencies": {
        "title": "Circular dependency detection",
        "params": ["depth"],
        "cypher": lambda p: (
            f"MATCH path = {c('f', 'File')}-[:IMPORTS*2..{_depth(p.get('depth'), 4, 6)}]->(f) "
            "RETURN [n IN nodes(path) | n.path] AS cycle, path LIMIT $limit"
        ),
    },
    "impact": {
        "title": "Impact analysis (who depends on X)",
        "params": ["name", "depth"],
        "cypher": lambda p: (
            "MATCH (t:RepoLens {repolens_project: $project}) WHERE t.path = $name OR t.fullName = $name OR t.name = $name "
            f"WITH t LIMIT 5 MATCH path = (x:RepoLens)-[:IMPORTS|CALLS|DEPENDS_ON|EXPOSES|CONSUMES*1..{_depth(p.get('depth'), 3, 5)}]->(t) "
            "RETURN path LIMIT $limit"
        ),
    },
    "shortest_path": {
        "title": "Shortest discovered dependency path",
        "params": ["from", "to"],
        "cypher": lambda p: (
            "MATCH (a:RepoLens {repolens_project: $project}) WHERE a.path = $from OR a.fullName = $from OR a.name = $from "
            "WITH a ORDER BY a.repolens_concept = 'File' DESC LIMIT 1 "
            "MATCH (b:RepoLens {repolens_project: $project}) WHERE b.path = $to OR b.fullName = $to OR b.name = $to "
            "WITH a, b ORDER BY b.repolens_concept = 'File' DESC LIMIT 1 "
            "MATCH path = shortestPath((a)-[:IMPORTS|CALLS|DEPENDS_ON|EXPOSES|CONSUMES|CONTAINS*..8]-(b)) RETURN path"
        ),
    },
    "dependencies_of": {
        "title": "Dependency chain of X",
        "params": ["name", "depth"],
        "cypher": lambda p: (
            "MATCH (t:RepoLens {repolens_project: $project}) WHERE t.path = $name OR t.fullName = $name OR t.name = $name "
            f"WITH t LIMIT 5 MATCH path = (t)-[:IMPORTS|CALLS|DEPENDS_ON|EXPOSES|CONTAINS*1..{_depth(p.get('depth'), 3, 4)}]->(x) "
            "RETURN path LIMIT $limit"
        ),
    },
    "endpoint_callers": {
        "title": "Who calls this API endpoint",
        "params": ["name"],
        "cypher": lambda p: (
            f"MATCH {c('e', 'APIEndpoint')} WHERE toLower(e.route) CONTAINS toLower($name) "
            "OPTIONAL MATCH k = (caller)-[:CONSUMES]->(e) OPTIONAL MATCH h = (handler)-[:EXPOSES]->(e) RETURN e, k, h LIMIT $limit"
        ),
    },
}


def list_templates() -> list[dict]:
    return [{"key": k, "title": v["title"], "params": v["params"]} for k, v in TEMPLATES.items()]


def run_template(key: str, project: str, params: dict | None = None, limit: int = 100, db: str | None = None) -> dict:
    t = TEMPLATES.get(key)
    if not t:
        raise GraphError("not_found", f"Unknown query template: {key}")
    params = {k: v for k, v in (params or {}).items() if k in t["params"]}
    for k in t["params"]:
        if k != "depth" and not params.get(k):
            raise GraphError("invalid_query", f"Parameter '{k}' is required for {t['title']}.")
    cypher = t["cypher"](params)
    query_params = {"project": project, "limit": max(1, min(int(limit), 500)), **{k: v for k, v in params.items() if k != "depth"}}
    result = run_read(cypher, query_params, db=db, limit=query_params["limit"])
    return result | {"template": key, "title": t["title"], "cypher": cypher}

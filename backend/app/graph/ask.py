"""Ask the knowledge graph: question -> approved template -> bounded graph evidence -> grounded answer.

No model-generated Cypher is executed: questions are routed to parameterized templates (queries.TEMPLATES or the
migration engine), and every graph call runs through the read-only executor.
"""

from __future__ import annotations

import re

from .. import migration
from ..ai import ProviderError
from .connection import GraphError
from .queries import TEMPLATES, run_template
from .readonly import run_read

ROUTES = [  # (pattern, template, needs a name)
    (r"not mapped|unmapped|need(s)? review|no legacy counterpart|target.only|migration", "migration", False),
    (r"frontend.{0,20}(database|db)|end.to.end|full .*flow", "database_lineage", False),
    (r"which methods call|who calls|callers? of|call(s)? (this|the) (api|endpoint)", "endpoint_callers", True),
    (r"affected|impact|depend(s)? on (this|it)|which .* depend on|controllers? depend", "impact", True),
    (r"dependency chain|depends on|dependencies of", "dependencies_of", True),
    (r"database|tables?|data store|lineage", "database_lineage", False),
    (r"auth|authori[sz]|authenticat|permission", "auth_relationships", False),
    (r"tests?\b|test coverage|traceab", "test_traceability", False),
    (r"cycle|circular", "circular_dependencies", False),
    (r"frontend|backend|api mapping|consum", "frontend_backend", False),
    (r"endpoint|route|api", "api_endpoints", False),
    (r"module", "module_dependencies", False),
]


def extract_name(question: str) -> str | None:
    quoted = re.findall(r"[\"'`]([^\"'`]{2,120})[\"'`]", question)
    if quoted:
        return quoted[0]
    candidates = re.findall(r"[A-Za-z_][\w./:-]*[A-Z_./][\w./:-]*|/[\w/{}:-]+", question)  # CamelCase, paths, snake_case, routes
    stop = {"API", "I", "Show", "Which", "What", "Who"}
    candidates = [c for c in candidates if c not in stop]
    return max(candidates, key=len) if candidates else None


def route(question: str) -> tuple[str, str | None]:
    q = question.lower()
    for pattern, template, needs_name in ROUTES:
        if re.search(pattern, q):
            name = extract_name(question) if needs_name else None
            if needs_name and not name:
                continue
            return template, name
    return "project_overview", None


def resolve_name(project: str, name: str) -> str:
    """Prefer the exact stored identifier (path / fullName / name) of the best-matching node."""
    hit = run_read(
        "MATCH (n:RepoLens {repolens_project: $p}) WHERE n.path = $n OR n.fullName = $n OR n.name = $n RETURN n LIMIT 1",
        {"p": project, "n": name},
        limit=1,
    )
    if hit["rows"]:
        return name
    fuzzy = run_read(
        "MATCH (n:RepoLens {repolens_project: $p}) WHERE toLower(coalesce(n.fullName, n.path, n.name)) CONTAINS toLower($n) "
        "RETURN coalesce(n.fullName, n.path, n.name) AS key ORDER BY size(key) LIMIT 1",
        {"p": project, "n": name},
        limit=1,
    )
    return fuzzy["rows"][0]["key"] if fuzzy["rows"] else name


def answer(project: str, question: str, provider, migration_id: str | None = None) -> dict:
    template, name = route(question)
    if template == "migration":
        mid = migration_id or next((m["id"] for m in migration.list_all() if project in (m["legacy_project"], m["target_project"])), None)
        if not mid:
            return {
                "template": "migration",
                "answer": "No migration project includes this repository yet. Create one in Migration Studio.",
                "entities": [],
                "references": [],
                "graph": {"nodes": [], "relationships": []},
            }
        d = migration.details(mid)
        q = question.lower()
        if "review" in q:
            rows = [r for r in d["mappings"] if r["status"] in ("CANDIDATE", "REVIEW_REQUIRED")]
            head = f"{len(rows)} mapping(s) need review (similarity candidates are not proof of equivalence):"
        elif "counterpart" in q or "target" in q:
            rows = d["target_only"]
            head = f"{len(rows)} target component(s) have no legacy counterpart:"
        else:
            rows = [r for r in d["mappings"] if r["status"] in ("ANALYZED", "NOT_STARTED")]
            head = f"{len(rows)} legacy entit(ies) are not mapped to the target:"
        lines = [head] + [
            f"- `{r.get('legacy') or r.get('key')}`"
            + (f" → `{r['target']}` ({r['status']}, score {r['score']})" if r.get("target") else "")
            for r in rows[:40]
        ]
        return {
            "template": "migration",
            "answer": "\n".join(lines),
            "entities": rows[:40],
            "references": [],
            "graph": {"nodes": [], "relationships": []},
            "migration_id": mid,
        }
    params = {"name": resolve_name(project, name)} if name and "name" in TEMPLATES[template]["params"] else {}
    result = run_template(template, project, params, limit=80)
    nodes = result["graph"]["nodes"]
    refs = sorted(
        {
            f"{n['properties'].get('path')}" + (f":{n['properties']['line_start']}" if n["properties"].get("line_start") else "")
            for n in nodes
            if n["properties"].get("path")
        }
    )[:30]
    facts = [
        f"{'/'.join(n['labels'])} {n['properties'].get('fullName') or n['properties'].get('name')}"
        + (f" ({n['properties'].get('path')})" if n["properties"].get("path") else "")
        for n in nodes[:60]
    ]
    rels = [f"{r['type']} [{r['properties'].get('confidence', 'confirmed')}]" for r in result["graph"]["relationships"][:60]]
    base = {
        "template": template,
        "template_title": result["title"],
        "cypher": result["cypher"],
        "params": params,
        "graph": result["graph"],
        "rows": result["rows"][:50],
        "references": refs,
    }
    if not nodes and not result["rows"]:
        return base | {
            "answer": f"The graph has no evidence for this question (template: {result['title']}"
            f"{', name: ' + params['name'] if params else ''}). Has the project been synced to Neo4j?"
        }
    if provider.is_mock:
        lines = [f"**Graph answer (template: {result['title']}{', ' + params['name'] if params else ''})** — mock mode, no AI:", ""]
        lines += [f"- {f}" for f in facts[:25]]
        if rels:
            lines += ["", "Relationship types in the result: " + ", ".join(sorted(set(rels)))]
        return base | {"answer": "\n".join(lines)}
    context = (
        "Graph entities:\n"
        + "\n".join(facts)
        + "\n\nRelationships:\n"
        + "\n".join(f"{r['start']} -{r['type']}-> {r['end']} {r['properties']}" for r in result["graph"]["relationships"][:80])
    )
    try:
        gen = provider.generate(
            "You answer questions about a codebase using ONLY the knowledge-graph evidence given. Cite file paths. "
            "Mark inferred relationships as inferred. Say what is missing if the evidence is insufficient.",
            [{"role": "user", "content": f"{context[:30000]}\n\nQuestion: {question}"}],
            max_tokens=8000,
            effort="medium",
        )
    except ProviderError as e:
        raise GraphError("unavailable", f"AI provider error: {e}") from e
    return base | {"answer": gen.text}

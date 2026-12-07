"""Schema inspection and the compatibility adapter between an existing graph and RepoLens' model.

Everything here is read-only and bounded. Existing labels/relationship types are discovered, mapped to RepoLens
concepts through a versioned registry, and preserved when unknown. Relationship meaning (e.g. HAS_TARGET) is
reported from observed label pairs, never assumed.
"""

from __future__ import annotations

import neo4j
from neo4j import READ_ACCESS

from .connection import GraphError, classify, database, driver
from .readonly import quote_name

REGISTRY_VERSION = "1.0"
# RepoLens concept -> label names seen in parsers/tools that mean the same thing
CONCEPTS: dict[str, list[str]] = {
    "Project": ["Project", "Solution"],
    "Repository": ["Repository", "Repo"],
    "Directory": ["Directory", "Folder"],
    "File": ["File", "SourceFile"],
    "Namespace": ["Namespace", "Package"],
    "Module": ["Module"],
    "Class": ["Class", "ClassLike", "Type", "Struct", "Record"],
    "Interface": ["Interface"],
    "Method": ["Method", "Function", "Constructor"],
    "Property": ["Property"],
    "Field": ["Field"],
    "APIEndpoint": ["APIEndpoint", "Endpoint", "Route", "ApiEndpoint"],
    "FrontendComponent": ["FrontendComponent", "Component"],
    "FrontendPage": ["FrontendPage", "Page", "View"],
    "APIClient": ["APIClient", "ApiClient"],
    "Controller": ["Controller"],
    "Service": ["Service"],
    "RepositoryClass": ["RepositoryClass", "DataRepository"],
    "Adapter": ["Adapter"],
    "DTO": ["DTO", "Dto", "Model"],
    "Database": ["Database", "DbContext", "DataStore"],
    "Table": ["Table", "Entity"],
    "StoredProcedure": ["StoredProcedure", "Procedure"],
    "ExternalService": ["ExternalService"],
    "Middleware": ["Middleware"],
    "AuthPolicy": ["AuthPolicy", "Policy"],
    "Test": ["Test", "TestCase"],
    "MigrationMapping": ["MigrationMapping"],
}
REL_CONCEPTS: dict[str, list[str]] = {
    "HAS_FILE": ["HAS_FILE"],
    "CONTAINS": ["CONTAINS", "HAS_CLASS", "HAS_METHOD", "DECLARES", "HAS_MEMBER", "HAS_DIRECTORY"],
    "CALLS": ["CALLS", "INVOKES"],
    "IMPORTS": ["IMPORTS"],
    "DEPENDS_ON": ["DEPENDS_ON", "REFERENCES", "USES"],
    "EXPOSES": ["EXPOSES", "HAS_ENDPOINT"],
    "CONSUMES": ["CONSUMES"],
    "IMPLEMENTS": ["IMPLEMENTS", "INHERITS", "EXTENDS"],
    "INJECTS": ["INJECTS"],
    "READS_FROM": ["READS_FROM"],
    "WRITES_TO": ["WRITES_TO"],
    "QUERIES": ["QUERIES"],
    "TESTS": ["TESTS"],
    "AUTHENTICATES": ["AUTHENTICATES"],
    "AUTHORIZES": ["AUTHORIZES"],
    "MIGRATES_TO": ["MIGRATES_TO"],
    "MAPS_TO": ["MAPS_TO"],
}
IDENTITY_KEYS = ["repolens_id", "id", "fullName", "full_name", "qualifiedName", "path", "filePath", "name"]
REPOLENS_LABEL = "RepoLens"
_LABEL_INDEX = {alias.lower(): concept for concept, aliases in CONCEPTS.items() for alias in aliases}
_REL_INDEX = {alias.upper(): concept for concept, aliases in REL_CONCEPTS.items() for alias in aliases}


def internal_read(cypher: str, params: dict | None = None, db: str | None = None, timeout: float = 15) -> list[dict]:
    """Trusted, fixed RepoLens queries (never user text), in a READ access-mode transaction."""
    try:
        with driver().session(database=database(db), default_access_mode=READ_ACCESS) as s:
            return s.execute_read(neo4j.unit_of_work(timeout=timeout)(lambda tx: tx.run(cypher, params or {}).data()))
    except Exception as e:  # noqa: BLE001
        raise classify(e) from e


def concept_for_label(label: str) -> str | None:
    return _LABEL_INDEX.get(label.lower())


def concept_for_rel(rel: str) -> str | None:
    return _REL_INDEX.get(rel.upper())


def inspect(db: str | None = None) -> dict:
    labels = [r["label"] for r in internal_read("CALL db.labels() YIELD label RETURN label ORDER BY label", db=db)]
    rels = [
        r["relationshipType"]
        for r in internal_read(
            "CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType ORDER BY relationshipType", db=db
        )
    ]
    props = [
        r["propertyKey"] for r in internal_read("CALL db.propertyKeys() YIELD propertyKey RETURN propertyKey ORDER BY propertyKey", db=db)
    ]
    label_counts = [
        {"label": lbl, "count": internal_read(f"MATCH (n:{quote_name(lbl)}) RETURN count(n) AS c", db=db)[0]["c"]} for lbl in labels
    ]
    rel_counts = [
        {"type": t, "count": internal_read(f"MATCH ()-[r:{quote_name(t)}]->() RETURN count(r) AS c", db=db)[0]["c"]} for t in rels
    ]
    try:
        constraints = internal_read(
            "SHOW CONSTRAINTS YIELD name, type, entityType, labelsOrTypes, properties "
            "RETURN name, type, entityType, labelsOrTypes, properties",
            db=db,
        )
        indexes = internal_read(
            "SHOW INDEXES YIELD name, type, entityType, labelsOrTypes, properties, state "
            "RETURN name, type, entityType, labelsOrTypes, properties, state",
            db=db,
        )
    except GraphError:
        constraints, indexes = [], []
    totals = (
        internal_read("MATCH (n) RETURN count(n) AS nodes", db=db)[0]
        | internal_read("MATCH ()-[r]->() RETURN count(r) AS relationships", db=db)[0]
    )
    return {
        "labels": label_counts,
        "relationship_types": rel_counts,
        "property_keys": props,
        "constraints": constraints,
        "indexes": indexes,
        "totals": totals,
    }


def compatibility(db: str | None = None) -> dict:
    """How the existing graph maps onto RepoLens' model, without changing anything."""
    info = inspect(db)
    labels, rels = [], []
    for item in info["labels"]:
        lbl = item["label"]
        keys = internal_read(
            f"MATCH (n:{quote_name(lbl)}) WITH n LIMIT 200 UNWIND keys(n) AS k RETURN k, count(*) AS c ORDER BY c DESC", db=db
        )
        present = [k["k"] for k in keys]
        identity = next((k for k in IDENTITY_KEYS if k in present), None)
        dupes = []
        if identity and item["count"]:
            dupes = internal_read(
                f"MATCH (n:{quote_name(lbl)}) WHERE n.{quote_name(identity)} IS NOT NULL "
                f"WITH n.{quote_name(identity)} AS key, count(*) AS c WHERE c > 1 RETURN key, c ORDER BY c DESC LIMIT 5",
                db=db,
                timeout=30,
            )
        concept = concept_for_label(lbl)
        labels.append(
            {
                "label": lbl,
                "count": item["count"],
                "concept": concept or (None if lbl != REPOLENS_LABEL else "RepoLens marker"),
                "status": "repolens" if lbl == REPOLENS_LABEL else ("mapped" if concept else "preserved (unknown to RepoLens)"),
                "properties": present[:30],
                "identity_key": identity,
                "missing": [k for k in ("name",) if k not in present] + ([] if identity else ["identity key (id/fullName/path/name)"]),
                "duplicate_candidates": [{"key": str(d["key"])[:200], "count": d["c"]} for d in dupes],
            }
        )
    for item in info["relationship_types"]:
        t = item["type"]
        patterns = internal_read(
            f"MATCH (a)-[r:{quote_name(t)}]->(b) WITH a, b LIMIT 2000 "
            "RETURN labels(a) AS from_labels, labels(b) AS to_labels, count(*) AS c ORDER BY c DESC LIMIT 8",
            db=db,
        )
        concept = concept_for_rel(t)
        rels.append(
            {
                "type": t,
                "count": item["count"],
                "concept": concept,
                "status": "mapped" if concept else "preserved (unknown to RepoLens)",
                "observed_patterns": patterns,
                "note": None if concept else "Meaning inferred only from observed endpoints; RepoLens does not assume semantics.",
            }
        )
    unknown = [x["label"] for x in labels if x["status"].startswith("preserved")]
    return {
        "registry_version": REGISTRY_VERSION,
        "labels": labels,
        "relationship_types": rels,
        "totals": info["totals"],
        "summary": {
            "mapped_labels": sum(1 for x in labels if x["status"] == "mapped"),
            "unknown_labels": unknown,
            "mapped_relationships": sum(1 for x in rels if x["status"] == "mapped"),
            "labels_with_duplicates": [x["label"] for x in labels if x["duplicate_candidates"]],
            "repolens_nodes": next((x["count"] for x in labels if x["label"] == REPOLENS_LABEL), 0),
        },
    }


def preferred_label(concept: str, existing_labels: list[str]) -> str:
    """Reuse the label the existing graph already uses for a concept (e.g. ClassLike for Class); else RepoLens' name."""
    for alias in CONCEPTS.get(concept, [concept]):
        if alias in existing_labels:
            return alias
    return concept

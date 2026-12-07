"""Neo4j integration tests. They run ONLY against a disposable database given by NEO4J_TEST_URI (+ NEO4J_TEST_USERNAME /
NEO4J_TEST_PASSWORD) and refuse to wipe a database that is neither empty nor marked as a RepoLens test database."""

import os
import shutil

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("NEO4J_TEST_URI"), reason="set NEO4J_TEST_URI to a disposable Neo4j to run graph tests")

TEST_MARK = "RepoLensTestMarker"


@pytest.fixture(scope="module")
def graph_env():
    from app.graph import connection

    old = {k: os.environ.get(k) for k in ("NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD", "NEO4J_AUTH_MODE", "NEO4J_DATABASE")}
    os.environ["NEO4J_URI"] = os.environ["NEO4J_TEST_URI"]
    os.environ["NEO4J_USERNAME"] = os.environ.get("NEO4J_TEST_USERNAME", "neo4j")
    os.environ["NEO4J_PASSWORD"] = os.environ.get("NEO4J_TEST_PASSWORD", "")
    os.environ["NEO4J_AUTH_MODE"] = "basic"
    os.environ.pop("NEO4J_DATABASE", None)
    connection.reset()
    d = connection.driver()
    with d.session() as s:
        marked = s.run(f"MATCH (m:{TEST_MARK}) RETURN count(m) AS c").single()["c"]
        total = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
        if total and not marked:
            pytest.fail("NEO4J_TEST_URI points at a non-empty database without the RepoLens test marker; refusing to wipe it.")
        s.run("MATCH (n) DETACH DELETE n").consume()
        s.run(f"CREATE (:{TEST_MARK} {{note: 'disposable RepoLens test database'}})").consume()
        # synthetic graph shaped like an existing code parser's output (the schema named in the V3 brief)
        s.run("""
            CREATE (p:Project {name: 'LegacyApp', fullName: 'LegacyApp'})
            CREATE (d:Directory {name: 'Controllers', path: 'LegacyApp/Controllers'})
            CREATE (f:File {name: 'FuelController.cs', path: 'api/app/routes/items.py'})
            CREATE (c:ClassLike {name: 'FuelController', fullName: 'LegacyApp.FuelController'})
            CREATE (c2:ClassLike {name: 'FuelController', fullName: 'LegacyApp.FuelController'})
            CREATE (m:Method {name: 'GetFuelCost', fullName: 'LegacyApp.FuelController.GetFuelCost'})
            CREATE (e:APIEndpoint {name: 'GET /api/fuel', route: '/api/fuel'})
            CREATE (n:Namespace {name: 'LegacyApp'})
            CREATE (db:DbContext {name: 'FuelDbContext'})
            CREATE (p)-[:HAS_FILE]->(f), (p)-[:HAS_TARGET]->(n), (f)-[:CONTAINS]->(c), (c)-[:CONTAINS]->(m), (m)-[:EXPOSES]->(e),
                   (c)-[:USES]->(db)
        """).consume()
    yield connection
    for k, v in old.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    connection.reset()


def test_status_and_version(graph_env):
    st = graph_env.status()
    assert st["connected"] and st["version"] and st["edition"]
    assert "repolens-test" not in str(st), "password must never appear in status"
    assert any(d["name"] == "neo4j" for d in st["databases"])


def test_auth_failure_and_unreachable(graph_env):
    from app.graph.connection import GraphError

    os.environ["NEO4J_PASSWORD"] = "wrong-password"  # noqa: S105 - deliberately wrong
    graph_env.reset()
    st = graph_env.status()
    assert not st["connected"] and st["error"]["code"] == "auth"
    os.environ["NEO4J_PASSWORD"] = os.environ.get("NEO4J_TEST_PASSWORD", "")
    os.environ["NEO4J_URI"] = "bolt://127.0.0.1:9"
    graph_env.reset()
    st = graph_env.status()
    assert st["error"]["code"] == "unavailable"
    os.environ["NEO4J_URI"] = os.environ["NEO4J_TEST_URI"]
    graph_env.reset()
    os.environ.pop("NEO4J_URI")
    graph_env.reset()
    with pytest.raises(GraphError) as e:
        graph_env.driver()
    assert e.value.code == "not_configured"
    os.environ["NEO4J_URI"] = os.environ["NEO4J_TEST_URI"]
    graph_env.reset()


def test_read_only_enforcement(graph_env):
    from app.graph.connection import GraphError
    from app.graph.readonly import run_read

    ok = run_read("MATCH (c:ClassLike) RETURN c.name AS name, c ORDER BY name", limit=10)
    assert ok["count"] == 2 and ok["graph"]["nodes"] and ok["duration_ms"] >= 0
    for bad in [
        "CREATE (x:Hack)",
        "MATCH (n) DETACH DELETE n",
        "MATCH (n:ClassLike) SET n.hacked = true",
        "CREATE INDEX hack FOR (n:ClassLike) ON (n.name)",
        "CREATE USER eve SET PASSWORD 'x'",
        "SHOW USERS",
        "MERGE (x:Hack {id: 1}) RETURN x",
        "CALL db.createLabel('Hack')",
        "MATCH (n) RETURN n; MATCH (m) DELETE m",
    ]:
        with pytest.raises(GraphError) as e:
            run_read(bad)
        assert e.value.code in ("read_only_violation", "invalid_query"), bad
    assert run_read("MATCH (n:Hack) RETURN count(n) AS c")["rows"][0]["c"] == 0, "nothing may have been written"
    many = run_read("UNWIND range(1, 5000) AS i RETURN i", limit=100)
    assert many["count"] == 100 and many["truncated"]
    with pytest.raises(GraphError) as e:
        run_read("UNWIND range(1, 100000000) AS i WITH i WHERE i < 0 RETURN count(i)", timeout=1)
    assert e.value.code == "timeout"


def test_schema_compatibility_preserves_existing(graph_env):
    from app.graph import schema

    comp = schema.compatibility()
    labels = {x["label"]: x for x in comp["labels"]}
    assert labels["ClassLike"]["concept"] == "Class" and labels["DbContext"]["concept"] == "Database"
    assert labels[TEST_MARK]["status"].startswith("preserved")
    assert labels["ClassLike"]["duplicate_candidates"][0]["count"] == 2
    rels = {x["type"]: x for x in comp["relationship_types"]}
    assert rels["HAS_TARGET"]["status"].startswith("preserved") and rels["HAS_TARGET"]["observed_patterns"][0]["to_labels"] == ["Namespace"]
    assert schema.preferred_label("Class", list(labels)) == "ClassLike"


def _project(tmp_path, name):
    from app import config, jobs, store
    from app.security import validate_root

    from .conftest import FIXTURE

    repo = tmp_path / name
    shutil.copytree(FIXTURE, repo)
    meta = store.create_project(validate_root(str(repo)))
    jobs._jobs[meta["id"]] = {"status": "running"}
    jobs._run(meta["id"], str(repo))
    assert store.get_project(meta["id"])["analysis_status"] == "completed", config.DATA_DIR
    return meta["id"], repo


def test_sync_is_idempotent_isolated_and_incremental(graph_env, tmp_path):
    from app import config
    from app.graph import sync
    from app.graph.connection import GraphError
    from app.graph.readonly import run_read

    pid, repo = _project(tmp_path, "repo_a")
    p = sync.plan(pid)
    assert p["scope"]["nodes"] > 20 and p["scope"]["by_type"]["HAS_FILE"] >= 10
    assert p["label_map"]["Class"] == "ClassLike", "reuses the existing graph's label"
    assert any(c["kind"] == "existing_nodes_same_path" for c in p["conflicts"])
    with pytest.raises(GraphError) as e:  # writes are off by default
        sync.start(pid, p["token"])
    assert e.value.code == "writes_disabled"
    config.save_settings({"neo4j_allow_writes": True})
    try:
        with pytest.raises(GraphError):
            sync.start(pid, "wrong-token")
        first = sync.run_sync(pid, p, None)
        assert first["counters"]["nodes_created"] == p["scope"]["nodes"]
        second = sync.run_sync(pid, sync.plan(pid), None)
        assert second["counters"].get("nodes_created", 0) == 0 and second["counters"].get("relationships_created", 0) == 0
        dupes = run_read("MATCH (n:RepoLens) WITH n.repolens_id AS id, count(*) AS c WHERE c > 1 RETURN count(*) AS d")
        assert dupes["rows"][0]["d"] == 0
        parser = run_read("MATCH (n) WHERE NOT n:RepoLens RETURN count(n) AS c")["rows"][0]["c"]
        assert parser == 10, "existing parser nodes are untouched"
        pid_b, _ = _project(tmp_path, "repo_b")
        sync.run_sync(pid_b, sync.plan(pid_b), None)
        counts = {r["p"]: r["c"] for r in run_read("MATCH (n:RepoLens) RETURN n.repolens_project AS p, count(*) AS c")["rows"]}
        assert counts[pid] == counts[pid_b] == p["scope"]["nodes"], "projects do not mix"
        crossing = run_read("MATCH (a:RepoLens)-[r]->(b:RepoLens) WHERE a.repolens_project <> b.repolens_project RETURN count(r) AS c")
        assert crossing["rows"][0]["c"] == 0
        # incremental: remove a file, re-analyze, re-sync -> its nodes disappear, project B untouched
        (repo / "api" / "app" / "auth.py").unlink()
        from app import jobs

        jobs._jobs[pid] = {"status": "running"}
        jobs._run(pid, str(repo))
        third = sync.run_sync(pid, sync.plan(pid), None)
        assert "api/app/auth.py" in third["file_changes"]["removed_files"] and third["counters"]["nodes_deleted"] >= 1
        gone = run_read("MATCH (n:RepoLens {repolens_project: $p, path: 'api/app/auth.py'}) RETURN count(n) AS c", {"p": pid})
        assert gone["rows"][0]["c"] == 0
        b_after = run_read("MATCH (n:RepoLens {repolens_project: $p}) RETURN count(n) AS c", {"p": pid_b})["rows"][0]["c"]
        assert b_after == counts[pid_b]
    finally:
        config.save_settings({"neo4j_allow_writes": False})


def test_templates_graph_ask_and_routes(graph_env, tmp_path):
    from fastapi.testclient import TestClient

    from app import config
    from app.ai.mock_provider import MockProvider
    from app.graph import ask, queries, sync
    from app.main import app

    pid, _ = _project(tmp_path, "repo_q")
    config.save_settings({"neo4j_allow_writes": True})
    try:
        sync.run_sync(pid, sync.plan(pid), None)
    finally:
        config.save_settings({"neo4j_allow_writes": False})
    results = {
        k: queries.run_template(
            k,
            pid,
            {
                "name": "api/app/repositories/item_repository.py",
                "from": "api/app/routes/items.py",
                "to": "api/app/repositories/item_repository.py",
                "depth": 3,
            },
        )
        for k in queries.TEMPLATES
    }
    assert results["api_endpoints"]["count"] == 4
    assert results["frontend_backend"]["count"] >= 1, "web/App.jsx CONSUMES GET /api/items"
    assert results["database_lineage"]["count"] >= 1 and results["auth_relationships"]["count"] >= 2
    assert results["test_traceability"]["count"] >= 1 and results["impact"]["count"] >= 1 and results["shortest_path"]["count"] == 1
    assert results["circular_dependencies"]["count"] == 0
    tables = {
        (r["type"], n["properties"]["name"])
        for r in results["table_access"]["graph"]["relationships"]
        for n in results["table_access"]["graph"]["nodes"]
        if n["id"] == r["end"]
    }
    assert {("READS_FROM", "items"), ("WRITES_TO", "items"), ("READS_FROM", "users"), ("WRITES_TO", "users")} <= tables
    assert all(r["properties"]["confidence"] == "inferred" for r in results["table_access"]["graph"]["relationships"])
    a = ask.answer(pid, "What could be affected by changing item_repository.py?", MockProvider())
    assert a["template"] == "impact" and a["references"] and "mock" in a["answer"].lower()
    assert ask.route("Which database tables are accessed by this module?")[0] == "database_lineage"
    assert ask.route("Which methods call this API endpoint '/api/items'?") == ("endpoint_callers", "/api/items")

    client = TestClient(app, base_url="http://localhost")
    st = client.get("/api/neo4j/status").json()
    assert st["connected"] and "repolens-test" not in str(st)
    assert any(lbl["label"] == "ClassLike" for lbl in client.get("/api/neo4j/schema").json()["labels"])
    bad = client.post("/api/neo4j/query", json={"cypher": "MATCH (n) DETACH DELETE n"})
    assert bad.status_code == 403 and bad.json()["error"]["code"] == "neo4j_read_only_violation"
    ok = client.post(
        "/api/neo4j/query", json={"cypher": "MATCH (n:APIEndpoint:RepoLens {repolens_project: $p}) RETURN n", "params": {"p": pid}}
    )
    assert ok.json()["count"] == 4
    assert client.get("/api/neo4j/history").json()[0]["ok"] is True
    found = client.get("/api/neo4j/search", params={"q": "items.py", "project": pid}).json()
    nid = found["graph"]["nodes"][0]["id"]
    assert client.get("/api/neo4j/expand", params={"id": nid, "depth": 2}).json()["graph"]["relationships"]
    assert client.get("/api/neo4j/node", params={"id": nid}).json()["outgoing"]
    plan = client.get(f"/api/projects/{pid}/graph-sync/plan").json()
    assert plan["token"] and plan["target"]["uri"].startswith("bolt://")
    denied = client.post(f"/api/projects/{pid}/graph-sync", json={"token": plan["token"]})
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "neo4j_writes_disabled"
    graph = client.post(f"/api/projects/{pid}/graph-ask", json={"question": "Show the API endpoints"}).json()
    assert graph["template"] == "api_endpoints" and graph["graph"]["nodes"]

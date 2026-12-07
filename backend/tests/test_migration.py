"""Migration Studio: candidates, manual decisions, coverage, parity and reports (no Neo4j needed)."""

import shutil

import pytest
from fastapi.testclient import TestClient

from app import jobs, migration, store
from app.main import app
from app.security import validate_root

from .conftest import FIXTURE

client = TestClient(app, base_url="http://localhost")


def analysed(tmp_path, name, mutate=None):
    repo = tmp_path / name
    shutil.copytree(FIXTURE, repo)
    if mutate:
        mutate(repo)
    pid = store.create_project(validate_root(str(repo)))["id"]
    jobs._jobs[pid] = {"status": "running"}
    jobs._run(pid, str(repo))
    return pid


def modernise(repo):
    routes = repo / "api" / "app" / "routes" / "items.py"
    routes.write_text(
        routes.read_text().replace('prefix="/api"', 'prefix="/api/v2"')
        + '\n\n@router.get("/health")\ndef health():\n    return {"ok": True}\n'
    )
    users = repo / "server" / "src" / "routes" / "users.js"
    users.write_text(users.read_text().replace("router.post('/users', usersController.create)\n", ""))


@pytest.fixture(scope="module")
def mig(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("mig")
    legacy, target = analysed(tmp, "legacy"), analysed(tmp, "modern", modernise)
    r = client.post(
        "/api/migrations",
        json={
            "name": "Shop modernisation",
            "legacy_project": legacy,
            "target_project": target,
            "source_tech": "FastAPI v1",
            "target_tech": "FastAPI v2",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_candidates_are_never_verified(mig):
    d = client.get(f"/api/migrations/{mig}").json()
    maps = {m["legacy"]: m for m in d["mappings"]}
    items = maps["api:GET /api/items"]
    assert items["status"] == "CANDIDATE" and items["target"] == "api:GET /api/v2/items" and items["reasons"]
    assert maps["api:POST /users"]["status"] == "ANALYZED", "removed endpoint has no candidate"
    assert not any(m["status"] in ("MAPPED", "IMPLEMENTED", "VERIFIED") for m in d["mappings"]), "similarity never decides"
    assert any(t["key"] == "api:GET /api/v2/health" for t in d["target_only"])
    assert maps["table:items"]["status"] == "CANDIDATE" and maps["table:items"]["target"] == "table:items"


def test_engineer_decisions_and_verification_rules(mig):
    r = client.post(f"/api/migrations/{mig}/mappings", json={"legacy": "api:GET /api/items", "action": "status", "status": "VERIFIED"})
    assert r.status_code == 400 and "note" in r.json()["error"]["message"]
    client.post(f"/api/migrations/{mig}/mappings", json={"legacy": "api:GET /api/items", "action": "accept"})
    d = client.post(
        f"/api/migrations/{mig}/mappings",
        json={
            "legacy": "api:GET /api/items",
            "action": "status",
            "status": "VERIFIED",
            "note": "Contract test suite passes on both",
            "evidence": "ci run 42",
        },
    ).json()
    m = next(x for x in d["mappings"] if x["legacy"] == "api:GET /api/items")
    assert m["status"] == "VERIFIED" and m["evidence"] == ["ci run 42"] and [h["to"] for h in m["history"]] == ["MAPPED", "VERIFIED"]
    bad = client.post(f"/api/migrations/{mig}/mappings", json={"legacy": "api:POST /users", "action": "map", "target": "api:NOPE /x"})
    assert bad.status_code == 400
    client.post(
        f"/api/migrations/{mig}/mappings",
        json={"legacy": "api:POST /users", "action": "status", "status": "NOT_MIGRATING", "note": "Sign-up moved to the identity provider"},
    )
    rej = client.post(f"/api/migrations/{mig}/mappings", json={"legacy": "api:POST /api/items", "action": "reject"}).json()
    m = next(x for x in rej["mappings"] if x["legacy"] == "api:POST /api/items")
    assert m["status"] == "ANALYZED" and m["target"] is None
    again = client.post(f"/api/migrations/{mig}/analyze").json()
    m = next(x for x in again["mappings"] if x["legacy"] == "api:POST /api/items")
    assert m["target"] != "api:POST /api/v2/items", "a rejected candidate is not suggested again"
    kept = next(x for x in again["mappings"] if x["legacy"] == "api:GET /api/items")
    assert kept["status"] == "VERIFIED", "re-analysis keeps engineer decisions"


def test_coverage_parity_and_reports(mig):
    cov = client.get(f"/api/migrations/{mig}").json()["coverage"]["totals"]
    assert cov["verified"] == 1 and cov["not_migrating"] == 1 and cov["legacy_entities"] > 10
    par = client.get(f"/api/migrations/{mig}/parity").json()
    cats = {(f["legacy"] or {}).get("name") or f["target"]["name"]: f["category"] for f in par["findings"]}
    assert cats["GET /api/items"] in ("MATCHED", "PARTIALLY_MATCHED")
    assert cats["GET /api/v2/health"] == "TARGET_ONLY"
    assert "POST /users" not in cats, "NOT_MIGRATING entities are excluded from parity"
    assert all(f["evidence"] for f in par["findings"])
    md = client.get(f"/api/migrations/{mig}/reports/api-coverage")
    assert md.status_code == 200 and md.text.startswith("# API migration coverage") and "VERIFIED" in md.text
    csv = client.get(f"/api/migrations/{mig}/reports/component-mapping", params={"format": "csv"})
    assert csv.headers["content-type"].startswith("text/csv") and csv.text.splitlines()[0].startswith("kind,legacy,target,status")
    assert client.get(f"/api/migrations/{mig}/reports/nope").status_code == 400


def test_multiple_migrations_and_validation(mig, tmp_path):
    other = analysed(tmp_path, "third")
    m = client.get(f"/api/migrations/{mig}").json()["migration"]
    r = client.post("/api/migrations", json={"legacy_project": m["legacy_project"], "target_project": other})
    assert r.status_code == 201 and len(client.get("/api/migrations").json()) >= 2
    assert client.post("/api/migrations", json={"legacy_project": other, "target_project": other}).status_code == 400
    with pytest.raises(migration.MigrationError):
        migration.load("ffffffffffff")

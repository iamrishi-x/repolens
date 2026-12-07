"""End-to-end API flow against the fixture repository."""

import io
import time
import zipfile

from fastapi.testclient import TestClient

from app.main import app

from .conftest import FIXTURE

client = TestClient(app, base_url="http://localhost")


def wait_for_analysis(pid: str) -> dict:
    for _ in range(200):
        p = client.get(f"/api/projects/{pid}/progress").json()
        if p["status"] != "running":
            return p
        time.sleep(0.05)
    raise AssertionError("analysis did not finish")


def test_full_flow():
    assert client.get("/api/health").json()["ai"]["provider"] == "mock"
    r = client.post("/api/projects", json={"path": str(FIXTURE)})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert wait_for_analysis(pid)["status"] == "completed"

    project = client.get(f"/api/projects/{pid}").json()
    assert project["summary"]["endpoints"] == 4 and project["analyzed_at"]
    assert client.get(f"/api/projects/{pid}/files", params={"limit": 5}).json()["total"] > 5
    detail = client.get(f"/api/projects/{pid}/files/detail", params={"path": "api/app/models.py"}).json()
    assert {"Item", "NewItem"} <= {s["name"] for s in detail["symbols"]}
    assert len(client.get(f"/api/projects/{pid}/endpoints", params={"method": "GET"}).json()["items"]) == 2
    graph = client.get(f"/api/projects/{pid}/architecture").json()["graph"]
    assert any(e["type"] == "endpoint" for e in graph["entities"])
    search = client.get(f"/api/projects/{pid}/search", params={"q": "items"}).json()
    assert search["endpoints"] and search["files"]

    ep = client.get(f"/api/projects/{pid}/endpoints").json()["items"][0]
    assert client.get(f"/api/projects/{pid}/execution-flow", params={"endpoint_id": ep["id"]}).json()["nodes"]
    imp = client.post(f"/api/projects/{pid}/impact-analysis", json={"target_type": "module", "target": "api"}).json()
    assert imp["endpoints"]

    gen = client.post(f"/api/projects/{pid}/documentation/generate", json={"provider": "mock"}).json()
    assert gen["meta"]["provider"] == "mock" and gen["meta"]["stale"] is False
    readme = client.get(f"/api/projects/{pid}/documentation/README.md").json()["content"]
    assert readme.startswith("# sample_repo")
    assert client.put(f"/api/projects/{pid}/documentation/README.md", json={"content": readme + "\nEdited.\n"}).json()["saved"]
    assert client.get(f"/api/projects/{pid}/documentation/README.md").json()["content"].endswith("Edited.\n")
    fresh = client.post(f"/api/projects/{pid}/documentation/MODULES.md/regenerate", json={"provider": "mock"}).json()
    assert "## Module reference" in fresh["content"]
    z = client.get(f"/api/projects/{pid}/documentation/export")
    assert z.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert {"README.md", "API_REFERENCE.md", "diagrams/architecture.mmd"} <= set(names)
    assert not (FIXTURE / "README.md").read_text().endswith("Edited.\n"), "source files must never be overwritten"

    chat = client.post(f"/api/projects/{pid}/chat", json={"question": "Where is the items repository?"}).json()
    assert chat["sources"] and chat["provider"] == "mock"

    # re-analysis marks docs stale until regenerated
    client.post(f"/api/projects/{pid}/analyze")
    wait_for_analysis(pid)
    assert client.get(f"/api/projects/{pid}/documentation").json()["meta"]["stale"] is True

    assert client.get(f"/api/projects/{pid}/documentation/CONTRIBUTING.md").status_code == 200
    from app import jobs

    jobs._jobs[pid] = {"status": "running"}  # simulate an in-flight analysis
    r = client.delete(f"/api/projects/{pid}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "busy", "removal must wait for a running analysis"
    jobs._jobs.pop(pid)
    assert client.delete(f"/api/projects/{pid}").status_code == 200
    assert FIXTURE.joinpath("api/app/main.py").exists(), "removing a project must not delete source files"
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_error_envelope_and_validation():
    r = client.post("/api/projects", json={"path": "relative/dir"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_path"
    assert client.get("/api/projects/../../etc").status_code == 404
    assert client.get("/api/projects/zzz/analysis").json()["error"]["code"] == "not_found"
    pid = client.post("/api/projects", json={"path": str(FIXTURE), "analyze": False}).json()["id"]
    missing = client.get(f"/api/projects/{pid}/documentation/README.md")
    assert missing.status_code == 404, "a not-yet-generated document is 404, not a client error"
    assert client.get(f"/api/projects/{pid}/documentation/evil.md").status_code == 400
    client.delete(f"/api/projects/{pid}")
    r = client.post("/api/projects", json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert TestClient(app, base_url="http://evil.example").get("/api/health").status_code == 400  # DNS-rebinding guard


def test_settings_never_return_secrets():
    r = client.put("/api/settings/ai-provider", json={"api_key": "sk-ant-test-secret-value-123456", "provider": "mock"})
    body = r.text
    assert r.status_code == 200 and "sk-ant-test" not in body and r.json()["key_configured"] is True
    assert "memory only" in r.json()["key_source"]
    r = client.put("/api/settings/ai-provider", json={"clear_session_key": True})
    assert r.json()["key_configured"] is False
    assert client.post("/api/settings/ai-provider/test").json()["status"] == "mock"
    bad = client.put("/api/settings/ai-provider", json={"base_url": "http://evil.example"})
    assert bad.status_code == 400
    g = client.put("/api/settings/general", json={"extra_ignored_dirs": ["fixtures_out"], "max_file_kb": 256}).json()
    assert g["extra_ignored_dirs"] == ["fixtures_out"] and g["max_file_kb"] == 256
    assert client.put("/api/settings/general", json={"max_file_kb": 1}).status_code == 400


def test_analysis_never_resurrects_a_removed_project():
    from app import jobs, store

    pid = client.post("/api/projects", json={"path": str(FIXTURE), "analyze": False}).json()["id"]
    client.delete(f"/api/projects/{pid}")
    jobs._jobs[pid] = {"status": "running"}
    jobs._run(pid, str(FIXTURE))  # the job finishes after the project was removed
    assert jobs._jobs.pop(pid)["status"] == "failed"
    assert not (store.PROJECTS_DIR / pid).exists()


def test_failed_start_leaves_no_phantom_job(monkeypatch):
    import pytest

    from app import jobs, store

    pid = client.post("/api/projects", json={"path": str(FIXTURE), "analyze": False}).json()["id"]

    def broken(*_, **__):
        raise PermissionError("file locked")

    monkeypatch.setattr(store, "update_project", broken)
    with pytest.raises(PermissionError):
        jobs.start(pid)
    monkeypatch.undo()
    assert not jobs.is_running(pid), "a failed start must not block re-analysis or removal"
    assert client.delete(f"/api/projects/{pid}").status_code == 200


def test_registry_survives_concurrent_reads_and_writes():
    import threading

    from app import store

    pid = client.post("/api/projects", json={"path": str(FIXTURE), "analyze": False}).json()["id"]
    errors = []

    def writer():
        for i in range(60):
            try:
                store.update_project(pid, analysis_message=f"tick {i}")
            except Exception as e:  # noqa: BLE001
                errors.append(e)

    def reader():
        for _ in range(60):
            try:
                assert any(p["id"] == pid for p in store.list_projects())
            except Exception as e:  # noqa: BLE001
                errors.append(e)

    threads = [threading.Thread(target=f) for f in (writer, reader, reader, writer)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    client.delete(f"/api/projects/{pid}")
    assert not errors, errors[:3]

"""Scanner, analyzer, docs and provider tests against the fixture repository (read as data, never executed)."""

import os
from pathlib import Path

import pytest

from app import ai, config, docs, impact, retrieval, scanner
from app.ai.fable_provider import FableProvider
from app.security import UnsafePath, redact, safe_join, validate_root


# ---- security ----------------------------------------------------------------------------------


def test_safe_join_blocks_traversal(repo):
    assert safe_join(repo, "api/app/main.py") == (repo / "api/app/main.py").resolve()
    for bad in ("../outside.txt", "api/../../x", "C:/Windows/system32", "/etc/passwd"):
        with pytest.raises(UnsafePath):
            safe_join(repo, bad)


def test_validate_root_rejects_bad_roots(repo):
    assert validate_root(str(repo)) == repo.resolve()
    for bad in ("relative/path", str(repo / "missing"), str(repo / "README.md"), Path(repo.anchor).as_posix(), str(Path.home())):
        with pytest.raises(UnsafePath):
            validate_root(bad)


def test_symlink_outside_root_is_not_followed(repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("TOKEN = 'outside-root-content'\n")
    file_link = True
    try:
        os.symlink(outside, repo / "linked_dir", target_is_directory=True)
        os.symlink(outside / "secret.py", repo / "linked_file.py")
    except (OSError, NotImplementedError):
        if os.name != "nt":
            pytest.skip("cannot create symlinks here")
        import _winapi  # Windows junctions need no admin rights; file symlinks do

        _winapi.CreateJunction(str(outside), str(repo / "linked_dir"))
        file_link = False
    result = scanner.scan(str(repo), config.load_settings())
    paths = {f["path"]: f for f in result["files"]}
    assert not any(p.startswith("linked_dir/") for p in paths), "linked folders must not be entered"
    assert result["stats"]["skipped_dirs"].get("(linked folders)") == 1
    with pytest.raises(UnsafePath):
        safe_join(repo, "linked_dir/secret.py")
    if file_link:
        assert paths["linked_file.py"]["skipped"] == "link outside root"
        with pytest.raises(UnsafePath):
            safe_join(repo, "linked_file.py")


def test_url_literals_are_scrubbed():
    from app.security import scrub_url

    assert (
        scrub_url("https://admin:pw@api.example.com/v1?api_key=abc&x=1")
        == "https://<redacted>@api.example.com/v1?api_key=<redacted>&x=<redacted>"
    )
    assert scrub_url("/api/items") == "/api/items"


def test_redaction():
    text = redact('password = "hunter2"\nkey = sk-ant-abcdefghijklmnopqrstuv\n')
    assert "hunter2" not in text and "sk-ant-abc" not in text
    assert redact("db_password: hunter2", is_config=True) == "db_password: <redacted>"


# ---- scanning ----------------------------------------------------------------------------------


def test_ignore_rules_secrets_and_limits(repo):
    (repo / "api" / "huge.py").write_text("x = 1\n" * 40000)  # ~240 KB
    (repo / "logo.py").write_bytes(b"\x00\x01binary")
    (repo / "generated_stuff").mkdir()
    (repo / "generated_stuff" / "a.py").write_text("print(1)\n")
    settings = config.load_settings() | {"max_file_kb": 64, "extra_ignored_dirs": ["generated_stuff"]}
    result = scanner.scan(str(repo), settings)
    files = {f["path"]: f for f in result["files"]}
    assert not any("node_modules" in p or p.startswith("generated_stuff/") for p in files)
    assert files[".env"]["skipped"] == "secret file (never read)" and files[".env"]["lines"] == 0
    assert files["api/huge.py"]["skipped"] == "too large"
    assert files["logo.py"]["skipped"] == "binary"
    assert "node_modules" in result["stats"]["skipped_dirs"]


def test_detection(scanned):
    names = {f["name"] for f in scanned["frameworks"]}
    assert {"FastAPI", "SQLAlchemy", "Express", "React", "Vite", "Jest", "pytest"} <= names
    assert {lang["name"] for lang in scanned["languages"]} >= {"Python", "JavaScript"}
    kinds = {m["path"]: (m["kind"], m["kind_confidence"]) for m in scanned["analysis"]["modules"]}
    assert kinds["api"] == ("backend", "confirmed") and kinds["server"] == ("backend", "confirmed")
    assert kinds["web"] == ("frontend", "confirmed")


def test_symbols(scanned):
    files = {f["path"]: f for f in scanned["files"]}
    py = files["api/app/services/item_service.py"]
    assert py["symbol_method"] == "python-ast"
    assert {s["name"] for s in py["symbols"]} == {"list_items", "create_item"}
    js = files["server/src/services/userService.js"]
    assert js["symbol_method"] == "regex" and {"listUsers", "createUser"} <= {s["name"] for s in js["symbols"]}


def test_endpoints_with_handlers_auth_and_dto(scanned):
    eps = {(e["method"], e["path"]): e for e in scanned["analysis"]["endpoints"]}
    assert set(eps) == {("GET", "/api/items"), ("POST", "/api/items"), ("GET", "/users"), ("POST", "/users")}
    post = eps[("POST", "/api/items")]
    assert post["handler"] == "create_item" and post["handler_method"] == "python-ast"
    assert post["request"] == "body: NewItem" and post["response"] == "Item" and "get_current_user" in post["auth"]
    users = eps[("GET", "/users")]
    assert users["handler"] == "usersController.list" and users["auth"] == "requireAuth" and users["handler_method"] == "regex"
    assert "auth" not in eps[("POST", "/users")]


def test_relationships_have_evidence_and_confidence(scanned):
    a = scanned["analysis"]
    rels = {(r["from"], r["to"], r["type"]): r for r in a["relationships"]}
    assert rels[("web", "api", "http")]["confidence"] == "inferred"
    assert rels[("api", "db:SQLite", "database")]["confidence"] == "confirmed"
    assert rels[("server", "db:PostgreSQL", "database")]["confidence"] == "confirmed"
    for r in a["graph"]["relationships"]:
        assert r["confidence"] in ("confirmed", "inferred") and r["evidence"], r
    calls = {(c["from"], c["to"]) for c in a["calls"]}
    assert ("api/app/routes/items.py::create_item", "api/app/services/item_service.py::create_item") in calls
    assert ("api/app/services/item_service.py::list_items", "api/app/repositories/item_repository.py::fetch_all") in calls
    imports = {(e["from"], e["to"]) for e in a["file_imports"]}
    assert ("server/src/controllers/usersController.js", "server/src/services/userService.js") in imports


def test_mermaid_is_well_formed(scanned):
    arch = scanned["analysis"]["diagrams"]["architecture"]
    assert arch.startswith("flowchart TB") and arch.count("subgraph") == arch.count("\n  end")
    assert "-.->" in arch and '[("SQLite")]' in arch
    for line in arch.splitlines()[1:]:
        assert line.count('"') % 2 == 0, line  # every label quote is closed


def test_insights(scanned):
    ins = scanned["analysis"]["insights"]
    assert ins["orphan_candidates"] is not None and "api/app/main.py" not in ins["orphan_candidates"]
    assert ins["file_cycles"] == [] and ins["module_cycles"] == []


def test_execution_flow_and_impact(scanned):
    ep = next(e for e in scanned["analysis"]["endpoints"] if e["method"] == "GET" and e["path"] == "/api/items")
    flow = impact.execution_flow(scanned, ep["id"])
    labels = [n["label"] for n in flow["nodes"]]
    assert "list_items" in labels and "fetch_all" in labels and "SQLite" in labels
    assert "not a runtime trace" in flow["label"]
    result = impact.impact(scanned, "file", "api/app/repositories/item_repository.py")
    assert "api/app/services/item_service.py" in {d["path"] for d in result["direct"]}
    assert "api/app/routes/items.py" in {d["path"] for d in result["indirect"]}
    assert {e["path"] for e in result["endpoints"]} == {"/api/items"}
    assert "api/tests/test_items.py" in result["tests"]


def test_retrieval_cites_sources_and_skips_secrets(scanned):
    snippets = retrieval.retrieve(scanned, "Where are items inserted into the database?")
    assert snippets and snippets[0]["path"] == "api/app/repositories/item_repository.py"
    assert all(".env" != s["path"] for s in snippets)
    reply = retrieval.answer(scanned, "how are users listed", [], ai.get_provider("mock"))
    assert "Mock mode" in reply["answer"] and reply["sources"] and reply["sent_to_provider"] is False


# ---- docs and providers ------------------------------------------------------------------------


def test_mock_docs_are_grounded_and_secret_free(scanned, tmp_path, monkeypatch):
    monkeypatch.setattr(docs, "OUTPUT_DIR", tmp_path)
    docs.generate_all("0123456789ab", scanned, ai.get_provider("mock"))
    listing = docs.list_docs("0123456789ab")
    assert {d["name"] for d in listing["documents"] if d["exists"]} >= set(docs.DOCS)
    every = "".join(docs.get_doc("0123456789ab", n) for n in docs.DOCS)
    assert "fixture-secret-do-not-leak" not in every and "hunter2" not in every
    install = docs.get_doc("0123456789ab", "INSTALLATION.md")
    assert "pip install -r requirements.txt" in install and "npm install" in install and "SECRET_KEY" in install
    api_ref = docs.get_doc("0123456789ab", "API_REFERENCE.md")
    assert "`create_item`" in api_ref and "requireAuth" in api_ref
    context = docs.build_context(scanned)
    assert "fixture-secret-do-not-leak" not in context and "hunter2" not in context and "/api/items" in context
    with pytest.raises(docs.DocError):
        docs.get_doc("0123456789ab", "../../etc/passwd")


def test_parse_sections():
    text = "pre\n=== SECTION: overview ===\nHello\n=== SECTION: api ===\n| a |\n=== SECTION: bogus ===\nx"
    assert docs.parse_sections(text) == {"overview": "Hello", "api": "| a |"}


def test_fable_errors_are_typed(scanned):
    with pytest.raises(ai.ProviderError) as e:
        FableProvider(None, "claude-fable-5-2").health_check()
    assert e.value.code == "not_configured"
    unreachable = FableProvider("test-key", "claude-fable-5-2", base_url="http://127.0.0.1:9", timeout=5)
    with pytest.raises(ai.ProviderError) as e:  # nothing leaves the machine: port 9 is a closed local port
        unreachable.generate("s", [{"role": "user", "content": "hi"}], max_tokens=10)
    assert e.value.code in ("unavailable", "timeout")

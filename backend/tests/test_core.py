"""Self-check for scanner, analyzer and docs. Run: python -m tests.test_core  (or pytest)."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import ai, docs, scanner  # noqa: E402

FIXTURE = {
    "api/requirements.txt": "fastapi==0.110\nsqlalchemy\n",
    "api/app/__init__.py": "",
    "api/app/main.py": "from fastapi import FastAPI\nfrom app.routes import router\napp = FastAPI()\napp.include_router(router)\n",
    "api/app/routes.py": "from fastapi import APIRouter\nfrom .service import list_items\nrouter = APIRouter(prefix='/api')\n\n"
                         "@router.get('/items')\ndef items():\n    return list_items()\n",
    "api/app/service.py": "from .repo import fetch_all\n\ndef list_items():\n    return fetch_all()\n",
    "api/app/repo.py": "import sqlite3\n\ndef fetch_all():\n    return sqlite3.connect('x.db').execute('select 1').fetchall()\n",
    "api/tests/test_items.py": "from app.main import app\n",
    "web/package.json": '{"name": "web", "scripts": {"dev": "vite"}, "dependencies": {"react": "^19"}, "devDependencies": {"vite": "^8"}}',
    "web/src/main.tsx": "import { createRoot } from 'react-dom/client'\nimport App from './App'\ncreateRoot(document.body).render(<App />)\n",
    "web/src/App.tsx": "export default function App() {\n  fetch('/api/items')\n  return <div>hi</div>\n}\n",
    "web/.env": "SECRET_TOKEN=do-not-read\n",
    "web/.env.example": "API_URL=http://localhost:8000\nSECRET_TOKEN=changeme\n",
    "web/node_modules/react/index.js": "module.exports = {}\n",
}


def make_repo(tmp: Path) -> Path:
    for rel, text in FIXTURE.items():
        p = tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return tmp


def test_scan_analyze_and_docs():
    with tempfile.TemporaryDirectory() as tmp:
        project = scanner.scan(str(make_repo(Path(tmp))))
        a = project["analysis"]
        paths = {f["path"] for f in project["files"]}
        assert not any("node_modules" in p for p in paths), "ignored dirs must be skipped"
        env = next(f for f in project["files"] if f["path"] == "web/.env")
        assert env.get("sensitive") and env["lines"] == 0, ".env must never be read"

        names = {f["name"] for f in project["frameworks"]}
        assert {"FastAPI", "React", "Vite", "SQLAlchemy"} <= names, names
        assert {"/api/items"} == {e["path"] for e in a["endpoints"]}, a["endpoints"]

        kinds = {m["path"]: (m["kind"], m["kind_confidence"]) for m in a["modules"]}
        assert kinds["api"] == ("backend", "confirmed") and kinds["web"] == ("frontend", "confirmed"), kinds

        rels = {(r["from"], r["to"], r["type"]): r["confidence"] for r in a["relationships"]}
        assert rels[("web", "api", "http")] == "inferred", rels  # URL literal match is a heuristic
        assert rels[("api", "db:SQLite", "database")] == "confirmed", rels
        assert "-.->" in a["diagrams"]["architecture"] and "db0[(" in a["diagrams"]["architecture"]
        # routes -> service -> repository chain resolved from relative imports
        assert "L_controller" in a["diagrams"]["layers"] and "L_repository" in a["diagrams"]["layers"], a["diagrams"]["layers"]

        result = ai.generate_docs(project, ai.MockProvider())
        assert set(result["files"]) >= {"README.md", "ARCHITECTURE.md", "INSTALLATION.md", "diagrams/architecture.mmd"}
        assert not result["missing_sections"]
        install = result["files"]["INSTALLATION.md"]
        assert "pip install -r requirements.txt" in install and "npm install" in install
        assert "do-not-read" not in str(result) and "changeme" not in str(result), "secrets leaked"
        assert "SECRET_TOKEN" in install, "env var names should be documented"
        ctx = docs.build_context(project)
        assert "do-not-read" not in ctx and "changeme" not in ctx and "/api/items" in ctx


def test_helpers():
    text = "pre\n=== SECTION: overview ===\nHello\n=== SECTION: api ===\n| a |\n=== SECTION: bogus ===\nx"
    assert docs.parse_sections(text) == {"overview": "Hello", "api": "| a |"}
    red = docs.redact('password = "hunter2"\nkey = sk-ant-abcdefghijklmnopqrstuv\n')
    assert "hunter2" not in red and "sk-ant-abc" not in red
    assert docs.redact("db_password: hunter2", is_config=True) == "db_password: <redacted>"


if __name__ == "__main__":
    test_scan_analyze_and_docs()
    test_helpers()
    print("all checks passed")

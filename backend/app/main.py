"""RepoLens API. Binds to localhost; the frontend reaches it through the Vite dev proxy. Docs at /docs."""

from __future__ import annotations

import logging
import threading
import time
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import ai, config, docs, impact, jobs, migration, retrieval, scanner, store
from .config import OUTPUT_DIR
from .graph.connection import GraphError
from .graph_routes import GRAPH_STATUS
from .graph_routes import router as graph_router
from .security import UnsafePath, validate_root

logging.basicConfig(level=logging.INFO, format='{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
log = logging.getLogger("repolens.api")

app = FastAPI(title="RepoLens API", version="2.0", description="Local-first codebase intelligence. Never executes repository code.")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])  # blocks DNS rebinding
app.include_router(graph_router)


@app.middleware("http")
async def access_log(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code, (time.perf_counter() - started) * 1000)
    return response


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(HTTPException)
async def http_error(_, e: HTTPException):
    return error(e.status_code, "http_error", str(e.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(_, e: RequestValidationError):
    first = e.errors()[0] if e.errors() else {}
    where = ".".join(str(x) for x in first.get("loc", []) if x != "body")
    return error(422, "validation_error", f"{where}: {first.get('msg', 'invalid request')}" if where else "Invalid request")


@app.exception_handler(store.NotFound)
@app.exception_handler(impact.NotFound)
async def not_found(_, e):
    return error(404, "not_found", str(e))


@app.exception_handler(UnsafePath)
async def unsafe(_, e):
    return error(400, "invalid_path", str(e))


@app.exception_handler(docs.DocMissing)
async def doc_missing(_, e):
    return error(404, "not_found", str(e))


@app.exception_handler(docs.DocError)
async def doc_error(_, e):
    return error(400, "documentation_error", str(e))


@app.exception_handler(jobs.Busy)
async def busy(_, e):
    return error(409, "busy", str(e))


@app.exception_handler(GraphError)
async def graph_error(_, e: GraphError):
    return error(GRAPH_STATUS.get(e.code, 502), f"neo4j_{e.code}", str(e))


@app.exception_handler(migration.MigrationError)
async def migration_error(_, e: migration.MigrationError):
    return error(404 if "not found" in str(e).lower() else 400, "migration_error", str(e))


@app.exception_handler(ai.ProviderError)
async def provider_error(_, e: ai.ProviderError):
    return error(400 if e.code in ("not_configured", "invalid_request") else 502, f"provider_{e.code}", str(e))


def analysis_of(pid: str) -> dict:
    meta = store.get_project(pid)
    try:
        result = store.get_analysis(pid)
    except store.NotFound:
        raise HTTPException(404, "This project has not been analyzed yet. Run an analysis first.") from None
    result["analysis_status"] = meta["analysis_status"]
    return result


def page(items: list, offset: int, limit: int) -> dict:
    limit = max(1, min(limit, 5000))
    return {"total": len(items), "offset": offset, "limit": limit, "items": items[offset : offset + limit]}


# ---- system -------------------------------------------------------------------------------------


@app.get("/api/health")
def health():
    return {"status": "ok", "version": app.version, "schema_version": config.SCHEMA_VERSION, "ai": ai.provider_status()}


_picker_lock = threading.Lock()


@app.post("/api/system/pick-folder")
def pick_folder():
    """Opens the OS folder dialog on this machine (the backend is local). Nothing is listed over HTTP."""
    if not _picker_lock.acquire(blocking=False):
        raise HTTPException(409, "A folder dialog is already open.")
    try:
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askdirectory(title="Choose a repository folder for RepoLens", mustexist=True)
        root.destroy()
    except Exception as e:  # noqa: BLE001 - no display, missing Tk, etc.
        raise HTTPException(501, f"Native folder picker unavailable ({type(e).__name__}). Type the absolute path instead.") from e
    finally:
        _picker_lock.release()
    return {"path": path or None}


# ---- projects -----------------------------------------------------------------------------------


class AddProject(BaseModel):
    path: str = Field(min_length=1, max_length=1000)
    analyze: bool = True


@app.post("/api/projects", status_code=201)
def add_project(req: AddProject):
    root = validate_root(req.path)  # canonical path becomes an approved root
    meta = store.create_project(root)
    if req.analyze:
        try:
            jobs.start(meta["id"])
        except jobs.Busy:
            pass
    return store.get_project(meta["id"])


@app.get("/api/projects")
def list_projects():
    return [p | {"activity": p.get("activity", [])[:10], "has_docs": docs.read_meta(p["id"]) is not None} for p in store.list_projects()]


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return store.get_project(pid) | {"has_docs": docs.read_meta(pid) is not None}


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    store.get_project(pid)
    if jobs.is_running(pid):
        raise jobs.Busy("An analysis is running for this project. Remove it when the analysis finishes.")
    store.delete_project(pid)  # metadata + generated docs only; the repository is never touched
    return {"deleted": pid}


@app.post("/api/projects/{pid}/analyze", status_code=202)
def analyze(pid: str):
    return jobs.start(pid)


@app.get("/api/projects/{pid}/progress")
def progress(pid: str):
    return jobs.progress(pid)


@app.get("/api/projects/{pid}/analysis")
def get_analysis(pid: str):
    return analysis_of(pid)


@app.get("/api/projects/{pid}/files")
def list_files(pid: str, prefix: str = "", offset: int = 0, limit: int = 1000):
    items = [f for f in analysis_of(pid)["files"] if f["path"].startswith(prefix)]
    return page(items, offset, limit)


@app.get("/api/projects/{pid}/files/detail")
def file_detail(pid: str, path: str):
    f = next((f for f in analysis_of(pid)["files"] if f["path"] == path), None)
    if not f:
        raise HTTPException(404, "File not in the analysis.")
    return f  # metadata and extracted symbols only; file contents are never served


@app.get("/api/projects/{pid}/modules")
def modules(pid: str):
    return analysis_of(pid)["analysis"]["modules"]


@app.get("/api/projects/{pid}/dependencies")
def dependencies(pid: str):
    a = analysis_of(pid)["analysis"]
    return {"relationships": a["relationships"], "insights": a["insights"]}


@app.get("/api/projects/{pid}/endpoints")
def endpoints(pid: str, method: str = "", q: str = "", offset: int = 0, limit: int = 500):
    items = [
        e
        for e in analysis_of(pid)["analysis"]["endpoints"]
        if (not method or e["method"] == method.upper()) and (not q or q.lower() in f"{e['path']} {e['file']} {e.get('handler')}".lower())
    ]
    return page(items, offset, limit)


@app.get("/api/projects/{pid}/architecture")
def architecture(pid: str):
    a = analysis_of(pid)["analysis"]
    return {"graph": a["graph"], "diagrams": a["diagrams"], "notes": a["notes"]}


@app.get("/api/projects/{pid}/execution-flow")
def execution_flow(pid: str, endpoint_id: str):
    return impact.execution_flow(analysis_of(pid), endpoint_id)


class ImpactRequest(BaseModel):
    target_type: Literal["file", "module", "endpoint", "symbol"]
    target: str = Field(min_length=1, max_length=2000)


@app.post("/api/projects/{pid}/impact-analysis")
def impact_analysis(pid: str, req: ImpactRequest):
    result = impact.impact(analysis_of(pid), req.target_type, req.target)
    result["docs"] = impact.docs_mentioning(OUTPUT_DIR / pid, result["target"]["files"])
    return result


@app.get("/api/projects/{pid}/search")
def search(pid: str, q: str):
    q = q.strip().lower()
    if len(q) < 2:
        return {"files": [], "symbols": [], "endpoints": []}
    result = analysis_of(pid)
    files = [f["path"] for f in result["files"] if q in f["path"].lower()][:15]
    symbols = [
        {"name": s["name"], "kind": s["kind"], "path": f["path"], "line": s["line"]}
        for f in result["files"]
        for s in f.get("symbols", [])
        if q in s["name"].lower()
    ][:15]
    eps = [
        {"id": e["id"], "label": f"{e['method']} {e['path']}", "file": e["file"]}
        for e in result["analysis"]["endpoints"]
        if q in e["path"].lower()
    ][:10]
    return {"files": files, "symbols": symbols, "endpoints": eps}


# ---- documentation -----------------------------------------------------------------------------


class GenerateRequest(BaseModel):
    provider: Literal["auto", "fable", "mock"] = "auto"


@app.post("/api/projects/{pid}/documentation/generate")
def generate_docs(pid: str, req: GenerateRequest):
    project = analysis_of(pid)
    provider = ai.get_provider(None if req.provider == "auto" else req.provider)
    meta = docs.generate_all(pid, project, provider)
    store.add_activity(pid, "docs", f"Generated {len(docs.DOCS)} documents with {provider.label}")
    return documentation(pid) | {"generated": meta}


@app.get("/api/projects/{pid}/documentation")
def documentation(pid: str):
    meta = store.get_project(pid)
    listing = docs.list_docs(pid)
    if listing["meta"]:
        listing["meta"]["stale"] = listing["meta"].get("analysis_id") != meta.get("analysis_id")
    return listing


@app.get("/api/projects/{pid}/documentation/export")
def export_docs(pid: str, docs_param: str = ""):
    names = [n for n in docs_param.split(",") if n] or None
    data = docs.export_zip(pid, names)
    name = store.get_project(pid)["name"]
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{safe}-docs.zip"'})


@app.post("/api/projects/{pid}/documentation/{name:path}/regenerate")
def regenerate_doc(pid: str, name: str, req: GenerateRequest):
    project = analysis_of(pid)
    provider = ai.get_provider(None if req.provider == "auto" else req.provider)
    return {"name": name, "content": docs.regenerate_doc(project, name, provider), "provider": provider.name}


@app.get("/api/projects/{pid}/documentation/{name:path}")
def get_doc(pid: str, name: str):
    store.get_project(pid)
    return {"name": name, "content": docs.get_doc(pid, name)}


class SaveDoc(BaseModel):
    content: str


@app.put("/api/projects/{pid}/documentation/{name:path}")
def save_doc(pid: str, name: str, req: SaveDoc):
    store.get_project(pid)
    docs.save_doc(pid, name, req.content)
    store.add_activity(pid, "docs", f"Edited {name}")
    return {"name": name, "saved": True}


# ---- chat --------------------------------------------------------------------------------------


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = []
    provider: Literal["auto", "fable", "mock"] = "auto"


@app.post("/api/projects/{pid}/chat")
def chat(pid: str, req: ChatRequest):
    provider = ai.get_provider(None if req.provider == "auto" else req.provider)
    return retrieval.answer(analysis_of(pid), req.question, [m.model_dump() for m in req.history], provider)


# ---- settings ----------------------------------------------------------------------------------


@app.get("/api/settings/ai-provider")
def get_ai_settings():
    return ai.provider_status()


class AISettings(BaseModel):
    provider: Literal["auto", "fable", "mock"] | None = None
    model: str | None = Field(default=None, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    timeout_seconds: float | None = Field(default=None, ge=10, le=3600)
    api_key: str | None = Field(default=None, max_length=500)  # kept in memory only
    clear_session_key: bool = False


@app.put("/api/settings/ai-provider")
def put_ai_settings(req: AISettings):
    changes = {
        k: v
        for k, v in {
            "ai_provider": req.provider,
            "fable_model": req.model,
            "fable_base_url": req.base_url,
            "fable_effort": req.effort,
            "fable_timeout_seconds": req.timeout_seconds,
        }.items()
        if v is not None
    }
    if req.base_url and not req.base_url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise HTTPException(400, "Base URL must use https (or point at localhost).")
    try:
        config.save_settings(changes)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if req.clear_session_key:
        config.set_runtime_api_key(None)
    elif req.api_key:
        config.set_runtime_api_key(req.api_key)
    return ai.provider_status()


@app.post("/api/settings/ai-provider/test")
def test_ai():
    provider = ai.get_provider()
    return {"provider": provider.name, **provider.health_check()}


@app.get("/api/settings/general")
def get_general():
    s = config.load_settings()
    return {k: s[k] for k in ("extra_ignored_dirs", "max_file_kb", "max_files")} | {
        "builtin_ignored_dirs": sorted(scanner.IGNORED_DIRS),
        "data_dir": str(config.DATA_DIR),
        "output_dir": str(OUTPUT_DIR),
    }


class GeneralSettings(BaseModel):
    extra_ignored_dirs: list[str] | None = None
    max_file_kb: int | None = None
    max_files: int | None = None


@app.put("/api/settings/general")
def put_general(req: GeneralSettings):
    try:
        config.save_settings({k: v for k, v in req.model_dump().items() if v is not None})
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return get_general()

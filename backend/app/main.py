"""RepoLens API. Binds to localhost only; the frontend reaches it through the Vite dev proxy."""
from __future__ import annotations

import io
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import ai, scanner

DATA_DIR = Path(os.environ.get("REPOLENS_DATA_DIR", Path(__file__).resolve().parents[1] / "data")) / "projects"

app = FastAPI(title="RepoLens API")
# Blocks DNS-rebinding: only requests addressed to localhost are served.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def project_file(pid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", pid):
        raise HTTPException(404, "Unknown project")
    return DATA_DIR / f"{pid}.json"


def load(pid: str) -> dict:
    path = project_file(pid)
    if not path.exists():
        raise HTTPException(404, "Project not found. Scan the folder first.")
    return json.loads(path.read_text(encoding="utf-8"))


def save(project: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = project_file(project["id"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(project), encoding="utf-8")
    tmp.replace(path)  # atomic, so a crash never leaves a half-written project


@app.get("/api/health")
def health():
    provider = ai.get_provider()
    return {"status": "ok", "provider": provider.name, "model": provider.model, "fable_configured": ai.fable_configured()}


@app.get("/api/browse")
def browse(path: str = ""):
    try:
        folder = (Path(path).expanduser() if path else Path.home()).resolve(strict=True)
    except OSError:
        raise HTTPException(400, f"Folder not found: {path}")
    if not folder.is_dir():
        raise HTTPException(400, f"Not a folder: {folder}")
    dirs = []
    try:
        for entry in os.scandir(folder):
            try:
                if entry.is_dir() and not entry.name.startswith((".", "$")):
                    dirs.append(entry.name)
            except OSError:
                continue
    except PermissionError:
        raise HTTPException(403, f"Permission denied: {folder}")
    return {"path": str(folder), "parent": str(folder.parent) if folder.parent != folder else None,
            "dirs": sorted(dirs, key=str.lower), "drives": os.listdrives() if hasattr(os, "listdrives") else []}


class ScanRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


@app.post("/api/scan")
def scan(req: ScanRequest):
    folder = Path(req.path.strip().strip('"')).expanduser()
    if not folder.is_dir():
        raise HTTPException(400, f"Not a folder (or not accessible): {req.path}")
    try:
        project = scanner.scan(str(folder))
    except PermissionError as e:
        raise HTTPException(403, f"Permission denied while scanning: {e.filename}")
    previous = project_file(project["id"])
    if previous.exists():  # keep earlier docs, flagged stale, so a rescan never silently discards them
        old_docs = json.loads(previous.read_text(encoding="utf-8")).get("docs")
        if old_docs:
            project["docs"] = {**old_docs, "stale": True}
    save(project)
    return project


@app.get("/api/projects")
def list_projects():
    out = []
    for path in sorted(DATA_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if DATA_DIR.exists() else []:
        try:
            p = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"id": p["id"], "name": p["name"], "path": p["path"], "scanned_at": p["scanned_at"],
                    "has_docs": bool(p.get("docs"))})
    return out


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return load(pid)


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    path = project_file(pid)
    if path.exists():
        path.unlink()  # removes RepoLens' stored analysis only, never the user's repository
    return {"deleted": pid}


class GenerateRequest(BaseModel):
    provider: Literal["auto", "fable", "mock"] = "auto"


@app.post("/api/projects/{pid}/generate")
def generate(pid: str, req: GenerateRequest):
    project = load(pid)
    if not Path(project["path"]).is_dir():
        raise HTTPException(409, "The project folder no longer exists. Rescan or remove the project.")
    try:
        project["docs"] = ai.generate_docs(project, ai.get_provider(req.provider))
    except ai.ProviderError as e:
        raise HTTPException(502, str(e))
    save(project)
    return project["docs"]


@app.get("/api/projects/{pid}/export")
def export(pid: str):
    project = load(pid)
    if not project.get("docs"):
        raise HTTPException(404, "No documentation yet. Generate it first.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in project["docs"]["files"].items():
            z.writestr(name, content)
    filename = re.sub(r"[^\w.-]", "_", project["name"]) + "-docs.zip"
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})

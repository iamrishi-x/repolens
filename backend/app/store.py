"""JSON persistence: project registry (the approved roots), analysis results and activity."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_DIR, OUTPUT_DIR, SCHEMA_VERSION

PROJECTS_DIR = DATA_DIR / "projects"
_lock = threading.RLock()


class NotFound(LookupError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def project_id(root: Path) -> str:
    return hashlib.sha1(os.path.normcase(str(root)).encode(), usedforsecurity=False).hexdigest()[:12]


def _dir(pid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", pid or ""):
        raise NotFound("Unknown project")
    return PROJECTS_DIR / pid


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, default=str), encoding="utf-8")
    for attempt in range(20):
        try:
            tmp.replace(path)  # atomic: a crash never leaves half-written JSON
            return
        except PermissionError:  # Windows: a reader, antivirus or the indexer briefly holds the target open
            if attempt == 19:
                raise
            time.sleep(0.05)


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise NotFound("Project not found") from None


def list_projects() -> list[dict]:
    out = []
    with _lock:  # never read a project.json while it is being replaced
        dirs = list(PROJECTS_DIR.iterdir()) if PROJECTS_DIR.exists() else []
    for d in dirs:
        with _lock:
            try:
                out.append(_read(d / "project.json"))
            except (NotFound, ValueError, OSError):
                continue
    return sorted(out, key=lambda p: p.get("added_at", ""), reverse=True)


def get_project(pid: str) -> dict:
    with _lock:
        return _read(_dir(pid) / "project.json")


def save_project(meta: dict) -> dict:
    with _lock:
        _write(_dir(meta["id"]) / "project.json", meta)
    return meta


def create_project(root: Path) -> dict:
    pid = project_id(root)
    with _lock:
        try:
            return get_project(pid)
        except NotFound:
            pass
        meta = {
            "id": pid,
            "name": root.name,
            "root_path": str(root),
            "added_at": now(),
            "schema_version": SCHEMA_VERSION,
            "analysis_status": "not_started",
            "analyzed_at": None,
            "analysis_message": None,
            "activity": [],
        }
        save_project(meta)
        add_activity(pid, "project", f"Added {root}")
        return get_project(pid)


def update_project(pid: str, **changes) -> dict:
    with _lock:
        meta = get_project(pid)
        meta.update(changes)
        return save_project(meta)


def add_activity(pid: str, kind: str, message: str) -> None:
    with _lock:
        meta = get_project(pid)
        meta["activity"] = ([{"at": now(), "kind": kind, "message": message}] + meta.get("activity", []))[:50]
        save_project(meta)


def delete_project(pid: str) -> None:
    """Removes RepoLens metadata and generated docs only; never touches the repository."""
    with _lock:
        shutil.rmtree(_dir(pid), ignore_errors=True)
        shutil.rmtree(OUTPUT_DIR / pid, ignore_errors=True)


def get_analysis(pid: str) -> dict:
    with _lock:
        return _read(_dir(pid) / "analysis.json")


def save_analysis(pid: str, analysis: dict) -> None:
    with _lock:
        _write(_dir(pid) / "analysis.json", analysis)

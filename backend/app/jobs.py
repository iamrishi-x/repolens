"""Background analysis jobs with in-memory progress (one job per project at a time)."""

from __future__ import annotations

import logging
import threading
import time

from . import scanner, store
from .config import load_settings
from .security import UnsafePath, validate_root

log = logging.getLogger("repolens.jobs")
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


class Busy(RuntimeError):
    pass


def is_running(pid: str) -> bool:
    return _jobs.get(pid, {}).get("status") == "running"


def start(pid: str) -> dict:
    meta = store.get_project(pid)
    with _lock:
        if _jobs.get(pid, {}).get("status") == "running":
            raise Busy("An analysis is already running for this project.")
        job = {"status": "running", "stage": "queued", "percent": 0, "message": "", "started_at": store.now(), "error": None}
        _jobs[pid] = job
    try:
        store.update_project(pid, analysis_status="running", analysis_message=None)
        threading.Thread(target=_run, args=(pid, meta["root_path"]), daemon=True, name=f"analyze-{pid}").start()
    except Exception:
        _jobs.pop(pid, None)  # never leave a phantom "running" job that blocks re-analysis and removal
        raise
    return dict(job)


def _run(pid: str, root_path: str) -> None:
    job = _jobs[pid]

    def report(stage: str, percent: int, message: str) -> None:
        job.update(stage=stage, percent=percent, message=message)

    try:
        root = validate_root(root_path)  # the folder may have moved or been deleted since it was added
        result = scanner.scan(str(root), load_settings(), report)
        report("saving", 97, "Persisting results")
        result["analyzed_at"], result["analysis_id"] = store.now(), f"{time.time_ns():x}"
        store.get_project(pid)  # raises NotFound if the project was removed meanwhile: never resurrect its folder
        store.save_analysis(pid, result)
        s, status = result["stats"], result["status"]
        store.update_project(
            pid,
            analysis_status=status,
            analyzed_at=result["analyzed_at"],
            analysis_id=result["analysis_id"],
            analysis_message="; ".join(result["warnings"]) or None,
            summary={k: s[k] for k in ("files", "code_files", "code_lines", "modules", "endpoints", "relationships", "symbols")}
            | {"languages": len(result["languages"]), "frameworks": [f["name"] for f in result["frameworks"]][:8]},
        )
        store.add_activity(
            pid,
            "analysis",
            f"Analysis {status}: {s['files']:,} files, {s['modules']} modules, "
            f"{s['endpoints']} endpoints, {s['relationships']:,} relationships",
        )
        job.update(status=status, stage="done", percent=100, message="Analysis finished", finished_at=store.now())
    except store.NotFound:
        job.update(status="failed", stage="failed", error="Project was removed during analysis.", finished_at=store.now())
    except (UnsafePath, OSError, ValueError, RuntimeError, KeyError, TypeError) as e:
        log.exception("analysis failed for %s", pid)
        message = str(e) if isinstance(e, (UnsafePath, OSError)) else f"Analysis failed: {type(e).__name__}: {e}"
        job.update(status="failed", stage="failed", error=message, finished_at=store.now())
        try:
            store.update_project(pid, analysis_status="failed", analysis_message=message)
            store.add_activity(pid, "error", message)
        except store.NotFound:
            pass  # project was removed while the job ran


def progress(pid: str) -> dict:
    meta = store.get_project(pid)
    job = _jobs.get(pid)
    if job:
        return dict(job)
    status = meta["analysis_status"]
    if status == "running":  # metadata says running but no job exists: the backend restarted mid-scan
        status = "failed"
        store.update_project(pid, analysis_status="failed", analysis_message="Interrupted (backend restarted). Run analysis again.")
    return {
        "status": status,
        "stage": "idle",
        "percent": 100 if status in ("completed", "partial") else 0,
        "message": meta.get("analysis_message") or "",
        "error": meta.get("analysis_message") if status == "failed" else None,
    }

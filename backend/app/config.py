"""Paths, environment, and non-secret runtime settings."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]  # the repolens/ folder
SCHEMA_VERSION = "2.0"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines); real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(REPO_ROOT / ".env")

DATA_DIR = Path(os.environ.get("REPOLENS_DATA_DIR") or REPO_ROOT / "backend" / "data")
OUTPUT_DIR = Path(os.environ.get("REPOLENS_OUTPUT_DIR") or REPO_ROOT / "generated")
SETTINGS_FILE = DATA_DIR / "settings.json"

DEFAULT_SETTINGS = {
    "ai_provider": (os.environ.get("AI_PROVIDER") or "auto").lower(),  # auto | fable | mock
    "fable_model": os.environ.get("FABLE_MODEL") or "claude-fable-5-2",
    "fable_base_url": os.environ.get("FABLE_BASE_URL") or "",
    "fable_effort": os.environ.get("FABLE_EFFORT") or "high",
    "fable_timeout_seconds": float(os.environ.get("FABLE_TIMEOUT_SECONDS") or 600),
    "extra_ignored_dirs": [],
    "max_file_kb": 1024,
    "max_files": 20000,
    # Neo4j (non-secret; the password comes from NEO4J_PASSWORD or a session value held in memory)
    "neo4j_uri": "",
    "neo4j_username": "",
    "neo4j_database": "",
    "neo4j_auth_mode": "basic",
    "neo4j_allow_writes": False,
}
EDITABLE = {
    "ai_provider": str,
    "fable_model": str,
    "fable_base_url": str,
    "fable_effort": str,
    "fable_timeout_seconds": float,
    "extra_ignored_dirs": list,
    "max_file_kb": int,
    "max_files": int,
    "neo4j_uri": str,
    "neo4j_username": str,
    "neo4j_database": str,
    "neo4j_auth_mode": str,
    "neo4j_allow_writes": bool,
}

# Secrets live only in the environment or in process memory; never on disk, never sent to the browser.
_runtime_api_key: str | None = None


def api_key() -> str | None:
    return _runtime_api_key or os.environ.get("FABLE_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or None


def api_key_source() -> str | None:
    if _runtime_api_key:
        return "session (memory only, cleared when the backend stops)"
    if os.environ.get("FABLE_API_KEY"):
        return "environment: FABLE_API_KEY"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "environment: ANTHROPIC_API_KEY"
    return None


def set_runtime_api_key(key: str | None) -> None:
    global _runtime_api_key
    _runtime_api_key = (key or "").strip() or None


def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)
    try:
        stored = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        settings.update({k: v for k, v in stored.items() if k in EDITABLE})
    except (OSError, ValueError):
        pass
    return settings


def save_settings(changes: dict) -> dict:
    settings = load_settings()
    for key, value in changes.items():
        if key not in EDITABLE:
            raise ValueError(f"Unknown setting: {key}")
        kind = EDITABLE[key]
        if kind is list:
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ValueError(f"{key} must be a list of folder names")
            value = sorted({v.strip().strip("/\\") for v in value if v.strip()})
        elif kind is bool:
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false")
        else:
            value = kind(value)
        settings[key] = value
    if settings["ai_provider"] not in ("auto", "fable", "mock"):
        raise ValueError("ai_provider must be auto, fable or mock")
    if settings["fable_effort"] not in ("low", "medium", "high", "xhigh", "max"):
        raise ValueError("fable_effort must be low, medium, high, xhigh or max")
    if settings["neo4j_auth_mode"] not in ("basic", "none"):
        raise ValueError("neo4j_auth_mode must be basic or none")
    if settings["neo4j_uri"] and not re.match(r"^(bolt|neo4j)(\+s|\+ssc)?://", settings["neo4j_uri"]):
        raise ValueError("neo4j_uri must start with bolt://, neo4j://, bolt+s:// or neo4j+s://")
    if not 16 <= settings["max_file_kb"] <= 10240 or not 100 <= settings["max_files"] <= 200000:
        raise ValueError("max_file_kb must be 16-10240 and max_files 100-200000")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    return settings

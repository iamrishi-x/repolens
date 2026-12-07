"""Neo4j connection settings and driver lifecycle. Credentials never leave the backend.

Configuration (environment first, then Settings → Neo4j for non-secret values):
  NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE, NEO4J_AUTH_MODE (basic | none)
Nothing is assumed: without NEO4J_URI the integration reports "not configured" and RepoLens keeps working.
"""

from __future__ import annotations

import os
import re
import threading
import time

import neo4j
from neo4j import READ_ACCESS, GraphDatabase

from .. import config

_lock = threading.Lock()
_driver: neo4j.Driver | None = None
_driver_key: tuple | None = None
_session_password: str | None = None  # entered in the UI: memory only

GRAPH_KEYS = {"neo4j_uri": str, "neo4j_username": str, "neo4j_database": str, "neo4j_auth_mode": str, "neo4j_allow_writes": bool}


class GraphError(Exception):
    """User-facing Neo4j failure. code: not_configured | auth | unavailable | timeout | database_unavailable |
    read_only_violation | invalid_query | writes_disabled | confirmation_required | not_found"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def settings() -> dict:
    s = config.load_settings()
    return {
        "uri": os.environ.get("NEO4J_URI") or s.get("neo4j_uri") or "",
        "username": os.environ.get("NEO4J_USERNAME") or s.get("neo4j_username") or "",
        "database": os.environ.get("NEO4J_DATABASE") or s.get("neo4j_database") or "",
        "auth_mode": (os.environ.get("NEO4J_AUTH_MODE") or s.get("neo4j_auth_mode") or "basic").lower(),
        "allow_writes": bool(s.get("neo4j_allow_writes", False)),
    }


def password() -> str | None:
    return _session_password or os.environ.get("NEO4J_PASSWORD") or None


def set_session_password(value: str | None) -> None:
    global _session_password
    _session_password = (value or "").strip() or None
    reset()


def masked_uri(uri: str) -> str:
    return re.sub(r"//[^/@]*@", "//***@", uri)  # never echo userinfo embedded in a URI


def reset() -> None:
    global _driver, _driver_key
    with _lock:
        if _driver:
            try:
                _driver.close()
            except Exception:  # noqa: BLE001, S110 - closing a broken driver must not fail the caller
                pass
        _driver, _driver_key = None, None


def driver() -> neo4j.Driver:
    """Shared driver for the configured server; rebuilt when the configuration changes."""
    global _driver, _driver_key
    s = settings()
    if not s["uri"]:
        raise GraphError("not_configured", "Neo4j is not configured. Set NEO4J_URI (and credentials) or use Neo4j → Connection.")
    if s["auth_mode"] not in ("basic", "none"):
        raise GraphError("not_configured", "NEO4J_AUTH_MODE must be 'basic' or 'none'.")
    auth = None if s["auth_mode"] == "none" else (s["username"] or "neo4j", password() or "")
    key = (s["uri"], s["auth_mode"], s["username"], password())
    with _lock:
        if _driver is None or _driver_key != key:
            if _driver:
                _driver.close()
            _driver = GraphDatabase.driver(s["uri"], auth=auth, connection_timeout=5, max_transaction_retry_time=5, user_agent="RepoLens")
            _driver_key = key
        return _driver


def database(requested: str | None = None) -> str | None:
    return requested or settings()["database"] or None  # None = server default database


def classify(e: Exception) -> GraphError:
    if isinstance(e, GraphError):
        return e
    if isinstance(e, neo4j.exceptions.AuthError):
        return GraphError("auth", "Neo4j rejected the credentials. Check NEO4J_USERNAME / NEO4J_PASSWORD.")
    if isinstance(e, neo4j.exceptions.ServiceUnavailable):
        return GraphError("unavailable", "Cannot reach Neo4j at the configured URI (server down, wrong port, or firewall).")
    if isinstance(e, neo4j.exceptions.ClientError) and "TransactionTimedOut" in (e.code or ""):
        return GraphError("timeout", "The query exceeded the time limit.")
    if isinstance(e, neo4j.exceptions.TransientError) and "DatabaseUnavailable" in (e.code or ""):
        return GraphError("database_unavailable", f"The database is not available: {e.message}")
    if isinstance(e, neo4j.exceptions.ClientError) and ("AccessMode" in (e.code or "") or "Forbidden" in (e.code or "")):
        return GraphError("read_only_violation", "This statement writes data or changes the schema; RepoLens only runs read queries here.")
    if isinstance(e, neo4j.exceptions.ClientError) and "DatabaseNotFound" in (e.code or ""):
        return GraphError("not_found", f"Database not found: {e.message}")
    if isinstance(e, neo4j.exceptions.CypherSyntaxError):
        return GraphError("invalid_query", f"Cypher syntax error: {e.message}")
    if isinstance(e, neo4j.exceptions.Neo4jError):
        return GraphError("invalid_query", f"Neo4j error {e.code}: {e.message}")
    if isinstance(e, (OSError, TimeoutError)):
        return GraphError("unavailable", f"Connection problem: {type(e).__name__}")
    return GraphError("unavailable", f"Unexpected Neo4j error: {type(e).__name__}")


def status() -> dict:
    """Health check with diagnostics; never raises and never returns secrets."""
    s = settings()
    out = {
        "configured": bool(s["uri"]),
        "uri": masked_uri(s["uri"]),
        "username": s["username"] if s["auth_mode"] == "basic" else None,
        "auth_mode": s["auth_mode"],
        "database": s["database"] or "(server default)",
        "allow_writes": s["allow_writes"],
        "password_configured": bool(password()),
        "connected": False,
        "version": None,
        "edition": None,
        "databases": [],
        "diagnostics": [],
    }
    if not s["uri"]:
        out["diagnostics"].append("Not configured: set NEO4J_URI (e.g. bolt://localhost:7687) and credentials.")
        return out
    started = time.perf_counter()
    try:
        d = driver()
        d.verify_connectivity()
        out["connected"] = True
        out["latency_ms"] = round((time.perf_counter() - started) * 1000)
        with d.session(database="system", default_access_mode=READ_ACCESS) as sess:
            comp = sess.run("CALL dbms.components() YIELD name, versions, edition RETURN name, versions, edition").data()
            kernel = next((c for c in comp if c["name"] == "Neo4j Kernel"), comp[0] if comp else {})
            out["version"], out["edition"] = (kernel.get("versions") or [None])[0], kernel.get("edition")
            try:
                out["databases"] = sess.run(
                    "SHOW DATABASES YIELD name, currentStatus, requestedStatus, default, statusMessage "
                    "RETURN name, currentStatus, requestedStatus, default, statusMessage"
                ).data()
            except neo4j.exceptions.Neo4jError:
                out["diagnostics"].append("This user may not list databases (SHOW DATABASES not permitted).")
        target = database() or next((x["name"] for x in out["databases"] if x.get("default")), None)
        out["active_database"] = target
        info = next((x for x in out["databases"] if x["name"] == target), None)
        if info and info.get("currentStatus") != "online":
            out["diagnostics"].append(
                f"Database '{target}' is {info.get('currentStatus')}: {info.get('statusMessage') or 'see the Neo4j logs'}."
            )
            if "UnsupportedLogVersion" in (info.get("statusMessage") or "") or "Kernel Version" in (info.get("statusMessage") or ""):
                out["diagnostics"].append(
                    "The store was written by a newer Neo4j release; open it with that release (RepoLens will not modify it)."
                )
        if s["auth_mode"] == "none":
            out["diagnostics"].append(
                "Server accepts connections without authentication; consider enabling auth if it listens beyond localhost."
            )
    except Exception as e:  # noqa: BLE001 - status must report, not raise
        err = classify(e)
        out["error"] = {"code": err.code, "message": str(err)}
        out["diagnostics"].append(str(err))
    return out


GRAPH_SETTING_DEFAULTS = {
    "neo4j_uri": "",
    "neo4j_username": "",
    "neo4j_database": "",
    "neo4j_auth_mode": "basic",
    "neo4j_allow_writes": False,
}

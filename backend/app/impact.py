"""Static execution flows and estimated impact analysis over the persisted import/call graphs."""

from __future__ import annotations

import posixpath
from collections import defaultdict, deque
from pathlib import Path

FLOW_ROLES = {"service", "repository", "database", "model"}


class NotFound(LookupError):
    pass


def _index(project: dict):
    files = {f["path"]: f for f in project["files"]}
    fwd, back = defaultdict(set), defaultdict(set)
    for e in project["analysis"]["file_imports"]:
        fwd[e["from"]].add(e["to"])
        back[e["to"]].add(e["from"])
    return files, fwd, back


def _roles(f: dict | None) -> set:
    return {r["role"] for r in (f or {}).get("roles", [])}


def _symbol_line(files, path: str, name: str) -> int | None:
    return next((s["line"] for s in files.get(path, {}).get("symbols", []) if s["name"] == name), None)


def execution_flow(project: dict, endpoint_id: str, max_depth: int = 6) -> dict:
    a = project["analysis"]
    ep = next((e for e in a["endpoints"] if e["id"] == endpoint_id), None)
    if not ep:
        raise NotFound("Endpoint not found in the current analysis.")
    files, fwd, _ = _index(project)
    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    def node(nid, label, kind, path=None, line=None, confidence="confirmed", detail=None):
        nodes.setdefault(
            nid, {"id": nid, "label": label, "type": kind, "path": path, "line": line, "confidence": confidence, "detail": detail}
        )

    node(ep["id"], f"{ep['method']} {ep['path']}", "endpoint", ep["file"], ep["line"], detail=ep["evidence"])
    handler = ep.get("handler")
    if handler and handler != "inline handler":
        hid = f"{ep['file']}::{handler}"
        node(
            hid,
            handler,
            "handler",
            ep["file"],
            _symbol_line(files, ep["file"], handler) or ep["line"],
            "confirmed" if ep.get("handler_method") == "python-ast" else "inferred",
            f"detected by {ep.get('handler_method')}",
        )
    else:
        hid = f"file:{ep['file']}"
        node(hid, ep["file"].rsplit("/", 1)[-1], "file", ep["file"], ep["line"], detail="handler not identified")
    edges.append(
        {
            "source": ep["id"],
            "target": hid,
            "type": "handled_by",
            "confidence": nodes[hid]["confidence"],
            "evidence": f"{ep['file']}:{ep['line']}",
        }
    )

    # 1) Python call graph from the handler (resolved with the AST)
    calls_from = defaultdict(list)
    for c in a.get("calls", []):
        calls_from[c["from"]].append(c)
    visited_files = {ep["file"]}
    queue, seen = deque([(hid, 0)]), {hid}
    while queue:
        cur, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for c in calls_from.get(cur, []):
            tgt_path, sym = c["to"].split("::", 1)
            node(c["to"], sym, "function", tgt_path, _symbol_line(files, tgt_path, sym), "confirmed", "python-ast")
            edges.append(
                {
                    "source": cur,
                    "target": c["to"],
                    "type": "calls",
                    "confidence": "confirmed",
                    "evidence": f"call at {c['from'].split('::')[0]}:{c['line']}",
                }
            )
            visited_files.add(tgt_path)
            if c["to"] not in seen:
                seen.add(c["to"])
                queue.append((c["to"], depth + 1))

    # 2) File imports toward service/repository/data-access files: a dependency, not a proven call
    frontier = deque((p, 0) for p in list(visited_files))
    seen_files = set(visited_files)
    while frontier:
        path, depth = frontier.popleft()
        if depth >= 3:
            continue
        for dst in sorted(fwd.get(path, ())):
            f = files.get(dst)
            if dst in seen_files or not (_roles(f) & FLOW_ROLES):
                continue
            seen_files.add(dst)
            src_id = next(
                (n for n in nodes if nodes[n]["path"] == path and nodes[n]["type"] in ("handler", "function", "file")), f"file:{path}"
            )
            node(src_id, path.rsplit("/", 1)[-1], "file", path)
            node(
                f"file:{dst}",
                dst.rsplit("/", 1)[-1],
                sorted(_roles(f) & FLOW_ROLES)[0],
                dst,
                None,
                "inferred",
                "imported; no resolved call",
            )
            edges.append(
                {
                    "source": src_id,
                    "target": f"file:{dst}",
                    "type": "imports",
                    "confidence": "inferred",
                    "evidence": f"{path} imports {dst}",
                }
            )
            frontier.append((dst, depth + 1))

    # 3) Data stores reached by the visited files
    for path in seen_files:
        for tech in files.get(path, {}).get("db", []):
            node(f"database:{tech}", tech, "database")
            src = next((n for n in nodes if nodes[n]["path"] == path), f"file:{path}")
            edges.append(
                {
                    "source": src,
                    "target": f"database:{tech}",
                    "type": "uses",
                    "confidence": "confirmed",
                    "evidence": f"{path} imports {tech}",
                }
            )
    return {
        "endpoint": ep,
        "nodes": list(nodes.values()),
        "edges": edges,
        "label": "Static analysis — not a runtime trace. Solid steps are calls resolved from the Python AST or route "
        "declarations; dashed steps are file imports toward service/data files (a dependency, not a proven call).",
        "complete": bool(calls_from) or not ep["file"].endswith(".py"),
    }


def impact(project: dict, target_type: str, target: str, max_depth: int = 4) -> dict:
    a = project["analysis"]
    files, _, back = _index(project)
    is_test = lambda p: "test" in _roles(files.get(p))
    start: set[str] = set()
    label = target
    if target_type == "file":
        if target not in files:
            raise NotFound("File not found in the analysis.")
        start = {target}
    elif target_type == "module":
        start = (
            {f["path"] for f in project["files"] if f["path"] == target or f["path"].startswith(target + "/")}
            if target != "."
            else {f["path"] for f in project["files"] if "/" not in f["path"]}
        )
        if not start:
            raise NotFound("Module not found.")
    elif target_type == "endpoint":
        ep = next((e for e in a["endpoints"] if e["id"] == target), None)
        if not ep:
            raise NotFound("Endpoint not found.")
        start, label = {ep["file"]}, f"{ep['method']} {ep['path']}"
    elif target_type == "symbol":
        path = target.split("::", 1)[0]
        if path not in files:
            raise NotFound("Symbol not found.")
        start = {path}
    else:
        raise NotFound("target_type must be file, module, endpoint or symbol")

    # Go imports point at package folders: a file is also reachable through its folder
    keys = set(start) | {posixpath.dirname(p) for p in start if p.endswith(".go")}
    dependents: dict[str, dict] = {}
    queue = deque((k, 0) for k in keys)
    while queue:
        cur, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for src in sorted(back.get(cur, ())):
            if src in start or src in dependents:
                continue
            dependents[src] = {"path": src, "depth": depth + 1, "via": cur, "test": is_test(src)}
            queue.append((src, depth + 1))
            if src.endswith(".go"):
                queue.append((posixpath.dirname(src), depth + 1))

    callers = []
    if target_type == "symbol":
        callers = [{"from": c["from"], "line": c["line"]} for c in a.get("calls", []) if c["to"] == target]

    impacted = start | set(dependents)
    stems = {Path(p).stem.lower().removeprefix("test_") for p in start}
    tests = {p for p, d in dependents.items() if d["test"]} | {p for p in start if is_test(p)}
    if target_type in ("file", "symbol", "endpoint"):  # name matching is only meaningful for a single file
        tests |= {p for p in files if is_test(p) and any(s and len(s) > 2 and s in Path(p).stem.lower() for s in stems)}
    related_tests = sorted(tests)
    endpoints = [e for e in a["endpoints"] if e["file"] in impacted]
    modules = sorted(
        {e["module"] for e in endpoints}
        | {m["path"] for m in a["modules"] for p in impacted if p == m["path"] or p.startswith(m["path"] + "/")}
    )
    return {
        "target": {"type": target_type, "id": target, "label": label, "files": sorted(start)[:200]},
        "direct": sorted([d for d in dependents.values() if d["depth"] == 1 and not d["test"]], key=lambda d: d["path"]),
        "indirect": sorted([d for d in dependents.values() if d["depth"] > 1 and not d["test"]], key=lambda d: (d["depth"], d["path"]))[
            :300
        ],
        "callers": callers,
        "endpoints": endpoints[:200],
        "tests": related_tests[:100],
        "modules": modules,
        "label": "Estimated impact from static imports (and Python calls). Dynamic loading, reflection, configuration "
        "and runtime wiring are not visible, so this is a starting point, not a guarantee.",
    }


def docs_mentioning(output_dir: Path, paths: list[str]) -> list[str]:
    hits = []
    if output_dir.is_dir():
        for doc in sorted(output_dir.glob("*.md")):
            text = doc.read_text(encoding="utf-8", errors="replace")
            if any(p in text for p in paths[:50]):
                hits.append(doc.name)
    return hits

"""Migration Studio: legacy -> target mapping, coverage and parity, from persisted analyses (works without Neo4j).

Similarity is never treated as equivalence: generated mappings are CANDIDATE; only an explicit engineer action with a
note can set VERIFIED.
"""

from __future__ import annotations

import csv
import io
import json
import re
import threading
import uuid
from difflib import SequenceMatcher
from pathlib import Path

from . import store
from .config import DATA_DIR

STATUSES = ["NOT_STARTED", "ANALYZED", "CANDIDATE", "MAPPED", "IMPLEMENTED", "VERIFIED", "REVIEW_REQUIRED", "NOT_MIGRATING"]
PARITY = ["MATCHED", "PARTIALLY_MATCHED", "MISSING_IN_TARGET", "TARGET_ONLY", "NEEDS_MANUAL_REVIEW"]
KINDS = ["module", "api", "class", "method", "service", "repository", "dto", "database", "table"]
SUFFIXES = ("controller", "service", "services", "repository", "repo", "impl", "dto", "model", "manager", "handler", "dao", "entity")
THRESHOLD = 0.62
MIG_DIR = DATA_DIR / "migrations"
_lock = threading.RLock()


class MigrationError(ValueError):
    pass


# ---- entities ------------------------------------------------------------------------------------


def tokens(name: str) -> list[str]:
    parts = re.split(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])", name or "")
    return [p.lower() for p in parts if p and p.lower() not in SUFFIXES]


def norm_route(path: str) -> str:
    p = re.sub(r"\{[^}]*\}|:[A-Za-z_]\w*|<[^>]*>", "{}", (path or "").lower())
    p = re.sub(r"^/api(/v\d+)?", "", p)
    return p.rstrip("/") or "/"


def entities(pid: str) -> dict[str, dict]:
    """Comparable entities of one analysed project, keyed by '<kind>:<identifier>'."""
    a = store.get_analysis(pid)
    out: dict[str, dict] = {}
    files = {f["path"]: f for f in a["files"]}

    def add(kind, ident, name, **evidence):
        out[f"{kind}:{ident}"] = {"key": f"{kind}:{ident}", "kind": kind, "name": name, "tokens": tokens(name), **evidence}

    for m in a["analysis"]["modules"]:
        add(
            "module",
            m["path"],
            m["name"],
            path=m["path"],
            kind_detail=m["kind"],
            neighbours=sorted({r["to"] for r in a["analysis"]["relationships"] if r["from"] == m["path"]}),
        )
    for e in a["analysis"]["endpoints"]:
        mod = e["module"]
        add(
            "api",
            f"{e['method']} {e['path']}",
            f"{e['method']} {e['path']}",
            method=e["method"],
            route=e["path"],
            norm=norm_route(e["path"]),
            file=e["file"],
            line=e["line"],
            handler=e.get("handler"),
            request=e.get("request"),
            response=e.get("response"),
            auth=e.get("auth"),
            databases=next((m["databases"] for m in a["analysis"]["modules"] if m["path"] == mod), []),
        )
    imports_of: dict[str, set] = {}
    for imp in a["analysis"]["file_imports"]:
        imports_of.setdefault(imp["from"], set()).add(Path(imp["to"]).stem.lower())
    for f in a["files"]:
        roles = {r["role"] for r in f.get("roles", [])}
        if "test" in roles:
            continue
        stem = Path(f["path"]).stem
        nb = sorted(imports_of.get(f["path"], set()))
        for role, kind in (("service", "service"), ("repository", "repository")):
            if role in roles:
                add(kind, f["path"], stem, file=f["path"], neighbours=nb)
        for s in f.get("symbols", []):
            if s["kind"] == "class":
                kind = "dto" if "model" in roles or re.search(r"(dto|request|response|model)$", s["name"], re.I) else "class"
                add(kind, f"{f['path']}::{s['name']}", s["name"], file=f["path"], line=s["line"], neighbours=nb)
            elif s["kind"] in ("function", "method"):
                add("method", f"{f['path']}::{s['name']}", s["name"].split(".")[-1], file=f["path"], line=s["line"], qualname=s["name"])
    for d in a["analysis"]["databases"]:
        add("database", d["tech"], d["tech"], files=d["files"][:10])
    tables: dict[str, dict] = {}
    for f in a["files"]:
        for s in f.get("sql", []):
            t = tables.setdefault(s["table"], {"ops": set(), "files": set()})
            t["ops"].add(s["op"])
            t["files"].add(f["path"])
    for name, t in tables.items():  # table names come from SQL literals: evidence for database migration coverage
        add("table", name, name, operations=sorted(t["ops"]), files=sorted(t["files"])[:10])
    for e in out.values():
        if e["kind"] == "method" and e.get("file") in files:
            e["neighbours"] = sorted(imports_of.get(e["file"], set()))
    return out


def similarity(a: dict, b: dict) -> tuple[float, list[str]]:
    """Score 0..1 and the reasons. Name, route/contract and neighbourhood signals; never proof of equivalence."""
    why = []
    ta, tb = set(a["tokens"]), set(b["tokens"])
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    seq = SequenceMatcher(None, "".join(a["tokens"]), "".join(b["tokens"])).ratio()
    score = max(jac, seq) * 0.7
    if jac or seq > 0.5:
        why.append(f"name similarity {max(jac, seq):.2f}")
    if a["kind"] == "api":
        if a["method"] == b["method"]:
            score += 0.1
            why.append("same HTTP method")
        r = SequenceMatcher(None, a["norm"], b["norm"]).ratio()
        score = max(score, 0.75 * r + (0.15 if a["method"] == b["method"] else 0))
        why.append(f"route similarity {r:.2f} ({a['norm']} vs {b['norm']})")
        if a.get("request") and b.get("request"):
            rq = len(set(tokens(a["request"])) & set(tokens(b["request"]))) / max(
                1, len(set(tokens(a["request"])) | set(tokens(b["request"])))
            )
            score += 0.1 * rq
            why.append(f"request contract overlap {rq:.2f}")
        if a["method"] != b["method"] and "ANY" not in (a["method"], b["method"]):
            # a different HTTP method is a different operation: never a candidate on route similarity alone
            return min(round(score, 3), THRESHOLD - 0.01), [*why, f"different HTTP method ({a['method']} vs {b['method']})"]
    na, nbr = set(a.get("neighbours") or []), set(b.get("neighbours") or [])
    if na and nbr:
        n = len({t for x in na for t in tokens(x)} & {t for x in nbr for t in tokens(x)}) / max(
            1, len({t for x in na | nbr for t in tokens(x)})
        )
        score += 0.2 * n
        if n:
            why.append(f"dependency-neighbourhood overlap {n:.2f}")
    return min(round(score, 3), 1.0), why


# ---- persistence ---------------------------------------------------------------------------------


def _path(mid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", mid or ""):
        raise MigrationError("Unknown migration project")
    return MIG_DIR / f"{mid}.json"


def load(mid: str) -> dict:
    try:
        return json.loads(_path(mid).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise MigrationError("Migration project not found") from None


def save(m: dict) -> dict:
    MIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _path(m["id"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=1), encoding="utf-8")
    tmp.replace(_path(m["id"]))
    return m


def list_all() -> list[dict]:
    if not MIG_DIR.exists():
        return []
    out = []
    for p in sorted(MIG_DIR.glob("*.json")):
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
            out.append(
                {k: m[k] for k in ("id", "name", "legacy_project", "target_project", "source_tech", "target_tech", "created_at")}
                | {"summary": coverage(m)["totals"]}
            )
        except (OSError, ValueError, KeyError):
            continue
    return out


def create(name: str, legacy: str, target: str, source_tech: str = "", target_tech: str = "") -> dict:
    if legacy == target:
        raise MigrationError("Legacy and target must be different projects.")
    lm, tm = store.get_project(legacy), store.get_project(target)
    for p in (lm, tm):
        if not p.get("analysis_id"):
            raise MigrationError(f"Analyze '{p['name']}' before using it in a migration.")
    m = {
        "id": uuid.uuid4().hex[:12],
        "name": name.strip() or f"{lm['name']} → {tm['name']}",
        "legacy_project": legacy,
        "target_project": target,
        "legacy_name": lm["name"],
        "target_name": tm["name"],
        "source_tech": source_tech,
        "target_tech": target_tech,
        "created_at": store.now(),
        "baseline": {"legacy_snapshot": lm["analysis_id"], "target_snapshot": tm["analysis_id"]},
        "mappings": {},
        "rejected": [],
    }
    analyze(m)
    return save(m)


def analyze(m: dict) -> dict:
    """(Re)generate candidates. Decisions already made by engineers are kept untouched."""
    legacy, target = entities(m["legacy_project"]), entities(m["target_project"])
    rejected = {tuple(x) for x in m.get("rejected", [])}
    decided = {k for k, v in m["mappings"].items() if v["status"] not in ("ANALYZED", "CANDIDATE")}
    taken = {v["target"] for v in m["mappings"].values() if v.get("target") and v["status"] not in ("ANALYZED", "CANDIDATE")}
    for key, le in legacy.items():
        if key in decided:
            continue
        best, best_score, best_why = None, 0.0, []
        for tkey, te in target.items():
            if te["kind"] != le["kind"] or (key, tkey) in rejected or tkey in taken:
                continue
            score, why = similarity(le, te)
            if score > best_score:
                best, best_score, best_why = tkey, score, why
        if best and best_score >= THRESHOLD:
            m["mappings"][key] = {
                "legacy": key,
                "target": best,
                "kind": le["kind"],
                "status": "CANDIDATE",
                "method": "similarity",
                "score": best_score,
                "reasons": best_why,
                "notes": "",
                "evidence": [],
                "history": [],
            }
        else:
            m["mappings"][key] = {
                "legacy": key,
                "target": None,
                "kind": le["kind"],
                "status": "ANALYZED",
                "method": None,
                "score": round(best_score, 3),
                "reasons": best_why,
                "notes": "",
                "evidence": [],
                "history": [],
            }
    for key in list(m["mappings"]):
        if key not in legacy and m["mappings"][key]["status"] in ("ANALYZED", "CANDIDATE"):
            del m["mappings"][key]  # legacy entity no longer exists in the new snapshot
    m["analyzed_at"] = store.now()
    return m


def act(
    mid: str,
    legacy_key: str,
    action: str,
    target: str | None = None,
    note: str = "",
    status: str | None = None,
    evidence: str | None = None,
) -> dict:
    with _lock:
        m = load(mid)
        mp = m["mappings"].get(legacy_key)
        if not mp:
            raise MigrationError("Unknown legacy entity.")
        before = mp["status"]
        if action == "accept":
            if not mp.get("target"):
                raise MigrationError("There is no candidate to accept.")
            mp.update(status="MAPPED", method=f"{mp['method']} → accepted")
        elif action == "reject":
            if mp.get("target"):
                m.setdefault("rejected", []).append([legacy_key, mp["target"]])
            mp.update(target=None, status="ANALYZED", method=None)
        elif action == "map":
            if not target:
                raise MigrationError("Choose the target entity.")
            if target not in entities(m["target_project"]):
                raise MigrationError("That target entity does not exist in the target analysis.")
            mp.update(target=target, status="MAPPED", method="manual")
        elif action == "status":
            if status not in STATUSES:
                raise MigrationError(f"Status must be one of {', '.join(STATUSES)}")
            if status == "VERIFIED" and not note.strip():
                raise MigrationError("Verification requires a note describing how parity was checked.")
            if status in ("MAPPED", "IMPLEMENTED", "VERIFIED") and not mp.get("target"):
                raise MigrationError("Map a target entity first.")
            mp["status"] = status
        elif action == "note":
            pass
        else:
            raise MigrationError("Unknown action.")
        if note:
            mp["notes"] = note
        if evidence:
            mp.setdefault("evidence", []).append(evidence[:500])
        mp["history"].append({"at": store.now(), "action": action, "from": before, "to": mp["status"], "note": note[:500]})
        return save(m)


# ---- coverage, parity, reports -------------------------------------------------------------------


def coverage(m: dict) -> dict:
    by_kind: dict[str, dict[str, int]] = {}
    for mp in m["mappings"].values():
        by_kind.setdefault(mp["kind"], {s: 0 for s in STATUSES})[mp["status"]] += 1
    total = len(m["mappings"])
    count = lambda *ss: sum(1 for mp in m["mappings"].values() if mp["status"] in ss)
    mapped = count("MAPPED", "IMPLEMENTED", "VERIFIED")
    return {
        "totals": {
            "legacy_entities": total,
            "mapped": mapped,
            "candidates": count("CANDIDATE"),
            "unmapped": count("ANALYZED", "NOT_STARTED"),
            "implemented": count("IMPLEMENTED", "VERIFIED"),
            "verified": count("VERIFIED"),
            "review_required": count("REVIEW_REQUIRED"),
            "not_migrating": count("NOT_MIGRATING"),
            "readiness_pct": round(100 * count("VERIFIED", "NOT_MIGRATING") / total, 1) if total else 0.0,
            "mapped_pct": round(100 * (mapped + count("NOT_MIGRATING")) / total, 1) if total else 0.0,
        },
        "by_kind": by_kind,
    }


def details(mid: str) -> dict:
    m = load(mid)
    legacy, target = entities(m["legacy_project"]), entities(m["target_project"])
    mapped_targets = {mp["target"] for mp in m["mappings"].values() if mp.get("target")}
    rows = []
    for mp in sorted(m["mappings"].values(), key=lambda x: (KINDS.index(x["kind"]) if x["kind"] in KINDS else 99, x["legacy"])):
        rows.append(
            mp
            | {
                "legacy_entity": _brief(legacy.get(mp["legacy"])),
                "target_entity": _brief(target.get(mp["target"])) if mp.get("target") else None,
            }
        )
    target_only = [
        _brief(e)
        for k, e in target.items()
        if k not in mapped_targets and e["kind"] in ("api", "service", "repository", "module", "class", "dto")
    ]
    legacy_mods = {k: v for k, v in legacy.items() if v["kind"] == "module"}
    unresolved = []
    for k, mod in legacy_mods.items():
        if m["mappings"].get(k, {}).get("status") in ("MAPPED", "IMPLEMENTED", "VERIFIED"):
            for dep in mod.get("neighbours", []):
                if m["mappings"].get(f"module:{dep}", {}).get("status") not in ("MAPPED", "IMPLEMENTED", "VERIFIED", "NOT_MIGRATING"):
                    unresolved.append({"module": mod["name"], "depends_on": dep})
    return {
        "migration": {k: v for k, v in m.items() if k != "mappings"},
        "coverage": coverage(m),
        "mappings": rows,
        "target_only": target_only[:300],
        "unresolved_dependencies": unresolved,
        "target_choices": [{"key": k, "kind": e["kind"], "name": e["name"]} for k, e in target.items()][:5000],
    }


def _brief(e: dict | None) -> dict | None:
    if not e:
        return None
    return {
        k: e.get(k)
        for k in ("key", "kind", "name", "file", "line", "route", "method", "request", "response", "auth", "path")
        if e.get(k) is not None
    }


def parity(mid: str) -> dict:
    """Static parity evidence per API. MATCHED means the static evidence agrees, not that behaviour is equivalent."""
    m = load(mid)
    legacy, target = entities(m["legacy_project"]), entities(m["target_project"])
    tests_l, tests_t = _tests_by_file(m["legacy_project"]), _tests_by_file(m["target_project"])
    findings, used = [], set()
    for key, le in legacy.items():
        if le["kind"] != "api":
            continue
        mp = m["mappings"].get(key, {})
        if mp.get("status") == "NOT_MIGRATING":
            continue
        te = target.get(mp.get("target")) if mp.get("status") in ("MAPPED", "IMPLEMENTED", "VERIFIED", "CANDIDATE") else None
        if not te:
            findings.append(
                {
                    "legacy": _brief(le),
                    "target": None,
                    "category": "MISSING_IN_TARGET",
                    "checks": [],
                    "evidence": [f"{le['file']}:{le['line']} has no mapped target endpoint"],
                }
            )
            continue
        used.add(te["key"])
        checks = [
            ("HTTP method", le["method"], te["method"]),
            ("route", le["norm"], te["norm"]),
            ("request DTO", le.get("request"), te.get("request")),
            ("response DTO", le.get("response"), te.get("response")),
            ("authentication", bool(le.get("auth")), bool(te.get("auth"))),
            ("data stores", ", ".join(le.get("databases") or []) or None, ", ".join(te.get("databases") or []) or None),
            ("related tests", bool(tests_l.get(le["file"])), bool(tests_t.get(te["file"]))),
        ]
        rows = []
        for name, lv, tv in checks:
            state = "unknown" if lv in (None, "") and tv in (None, "") else ("match" if lv == tv else "differs")
            rows.append({"aspect": name, "legacy": lv, "target": tv, "result": state})
        known = [r for r in rows if r["result"] != "unknown"]
        differs = [r for r in known if r["result"] == "differs"]
        if len(known) < 3:
            cat = "NEEDS_MANUAL_REVIEW"
        elif not differs:
            cat = "MATCHED"
        elif rows[0]["result"] == "match":
            cat = "PARTIALLY_MATCHED"
        else:
            cat = "NEEDS_MANUAL_REVIEW"
        findings.append(
            {
                "legacy": _brief(le),
                "target": _brief(te),
                "category": cat,
                "checks": rows,
                "mapping_status": mp.get("status"),
                "evidence": [f"legacy {le['file']}:{le['line']}", f"target {te['file']}:{te['line']}"],
                "note": "Static evidence only; confirm behaviour with tests before marking VERIFIED.",
            }
        )
    for key, te in target.items():
        if te["kind"] == "api" and key not in used and key not in {mp.get("target") for mp in m["mappings"].values()}:
            findings.append(
                {"legacy": None, "target": _brief(te), "category": "TARGET_ONLY", "checks": [], "evidence": [f"{te['file']}:{te['line']}"]}
            )
    summary = {c: sum(1 for f in findings if f["category"] == c) for c in PARITY}
    return {"summary": summary, "findings": findings}


def _tests_by_file(pid: str) -> dict[str, list[str]]:
    a = store.get_analysis(pid)
    tests = {f["path"] for f in a["files"] if any(r["role"] == "test" for r in f.get("roles", []))}
    out: dict[str, list[str]] = {}
    for imp in a["analysis"]["file_imports"]:
        if imp["from"] in tests:
            out.setdefault(imp["to"], []).append(imp["from"])
    return out


REPORTS = {
    "component-mapping": "Legacy-to-target component mapping",
    "api-coverage": "API migration coverage",
    "database-coverage": "Database migration coverage",
    "workflow-parity": "Business workflow parity (API evidence)",
    "dependency-status": "Dependency migration status",
    "unmapped-legacy": "Unmapped legacy functionality",
    "unresolved-target": "Unresolved target dependencies",
    "verification": "Verification status",
    "readiness": "Migration readiness",
}


def report(mid: str, kind: str, fmt: str = "md") -> tuple[str, str]:
    if kind not in REPORTS:
        raise MigrationError("Unknown report")
    d = details(mid)
    rows: list[dict]
    if kind == "component-mapping":
        rows = [
            {
                "kind": r["kind"],
                "legacy": r["legacy"],
                "target": r["target"] or "",
                "status": r["status"],
                "method": r["method"] or "",
                "score": r["score"],
                "notes": r["notes"],
            }
            for r in d["mappings"]
        ]
    elif kind in ("api-coverage", "database-coverage"):
        kinds = ("api",) if kind == "api-coverage" else ("database", "table")
        rows = [
            {"kind": r["kind"], "legacy": r["legacy"], "target": r["target"] or "", "status": r["status"], "score": r["score"]}
            for r in d["mappings"]
            if r["kind"] in kinds
        ]
    elif kind == "workflow-parity":
        rows = [
            {
                "legacy": (f["legacy"] or {}).get("name", ""),
                "target": (f["target"] or {}).get("name", ""),
                "category": f["category"],
                "differences": "; ".join(c["aspect"] for c in f["checks"] if c["result"] == "differs"),
                "evidence": "; ".join(f["evidence"]),
            }
            for f in parity(mid)["findings"]
        ]
    elif kind == "dependency-status":
        rows = [{"kind": r["kind"], "legacy": r["legacy"], "status": r["status"]} for r in d["mappings"] if r["kind"] == "module"]
    elif kind == "unmapped-legacy":
        rows = [
            {"kind": r["kind"], "legacy": r["legacy"], "best_score": r["score"]}
            for r in d["mappings"]
            if r["status"] in ("ANALYZED", "NOT_STARTED")
        ]
    elif kind == "unresolved-target":
        rows = d["unresolved_dependencies"] + [{"module": "", "depends_on": "", "target_only": t["key"]} for t in d["target_only"]]
    elif kind == "verification":
        rows = [
            {
                "legacy": r["legacy"],
                "target": r["target"] or "",
                "status": r["status"],
                "notes": r["notes"],
                "last_change": (r["history"][-1]["at"] if r["history"] else ""),
            }
            for r in d["mappings"]
            if r["status"] != "ANALYZED"
        ]
    else:
        rows = [{"metric": k, "value": v} for k, v in d["coverage"]["totals"].items()]
    title = f"{REPORTS[kind]} — {d['migration']['name']}"
    if fmt == "csv":
        buf = io.StringIO()
        keys = list(dict.fromkeys(k for r in rows for k in r)) or ["empty"]
        w = csv.DictWriter(buf, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
        return buf.getvalue(), "text/csv"
    keys = list(dict.fromkeys(k for r in rows for k in r))
    cell = lambda v: str(v if v not in (None, "") else "—").replace("|", "\\|").replace("\n", " ")
    md = [
        f"# {title}",
        "",
        f"Generated {store.now()} by RepoLens. Candidate mappings come from similarity and are not proof of functional equivalence.",
        "",
    ]
    if rows:
        md += ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)] + [
            "| " + " | ".join(cell(r.get(k)) for k in keys) + " |" for r in rows
        ]
    else:
        md.append("_No rows._")
    return "\n".join(md) + "\n", "text/markdown"

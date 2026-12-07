"""Architecture analyzer: modules, evidence graph, relationships, cycles, insights and Mermaid diagrams.

Every relationship carries a confidence: "confirmed" (an import statement or call resolved to code inside the
repo, a DB library import, a route declaration) or "inferred" (a heuristic, e.g. a frontend URL literal that
matches a backend route prefix). Nothing is drawn without evidence. This is static analysis, not runtime tracing.
"""

from __future__ import annotations

import posixpath
import re
from collections import Counter, defaultdict

NON_CODE = {"Markdown", "JSON", "YAML", "TOML", "XML"}
CONTAINER_DIRS = {"src", "internal", "pkg", "packages", "apps", "services", "modules", "libs"}
TEST_DIRS = {"test", "tests", "__tests__", "spec", "e2e"}
KEY_ROLES = ["entrypoint", "controller", "service", "repository", "model", "database", "api-client"]
ROLE_PRIORITY = ["entrypoint", "controller", "repository", "service", "database", "model", "api-client", "ui-component"]
ROLE_LABELS = {
    "entrypoint": "Entry points",
    "controller": "Controllers / routes",
    "service": "Services",
    "repository": "Repositories",
    "model": "Models / schemas",
    "database": "Database access",
    "api-client": "API clients",
    "ui-component": "UI components",
}
KIND_LABELS = {
    "frontend": "Frontend",
    "fullstack": "Full-stack",
    "backend": "Backend",
    "cli": "CLI / tooling",
    "shared": "Shared / other",
    "tests": "Tests",
    "docs": "Docs",
}
JS_EXTS = ["", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", "/index.ts", "/index.tsx", "/index.js", "/index.jsx"]
ORPHAN_LANGS = {"Python", "TypeScript", "JavaScript", "Java", "Kotlin"}
NOT_ORPHAN = re.compile(r"(^|/)(__init__\.py|conftest\.py|setup\.py|manage\.py|[\w.-]+\.config\.[cm]?[jt]s|[\w.-]+\.d\.ts)$")
MAX_DIAGRAM_EDGES = 80


def is_code(f: dict) -> bool:
    return bool(f["language"]) and f["language"] not in NON_CODE


def is_test(f: dict) -> bool:
    return any(r["role"] == "test" for r in f.get("roles", []))


def primary_role(f: dict) -> str | None:
    roles = {r["role"] for r in f.get("roles", [])}
    return next((r for r in ROLE_PRIORITY if r in roles), None)


def importance(f: dict) -> tuple[int, int]:
    role = primary_role(f)
    return (ROLE_PRIORITY.index(role) if role else 99, -f["lines"])


# ---- modules -----------------------------------------------------------------------------------


def pick_modules(files: list[dict]) -> list[str]:
    tree: Counter = Counter()  # dir -> code files below it
    direct: Counter = Counter()  # dir -> code files directly in it
    for f in files:
        if is_code(f):
            parts = f["path"].split("/")
            direct["/".join(parts[:-1])] += 1
            for i in range(1, len(parts)):
                tree["/".join(parts[:i])] += 1

    def children(d: str) -> list[str]:
        prefix = d + "/" if d else ""
        return sorted(p for p in tree if p.startswith(prefix) and p != d and "/" not in p[len(prefix) :])

    base = ""
    for _ in range(3):  # descend through single wrapper folders such as src/
        kids = children(base)
        if len(kids) == 1 and direct[base] == 0:
            base = kids[0]
        else:
            break
    mods: list[str] = []
    for k in children(base):
        sub = children(k)
        if k.rsplit("/", 1)[-1].lower() in CONTAINER_DIRS and len(sub) >= 2:
            mods.extend(sub)
            if direct[k]:
                mods.append(k)
        else:
            mods.append(k)
    if len(mods) > 30:
        mods = children(base)
    return mods


def make_module_of(mods: list[str]):
    ordered = sorted(mods, key=len, reverse=True)

    def module_of(path: str) -> str:
        return next((m for m in ordered if path == m or path.startswith(m + "/")), ".")

    return module_of


# ---- import and call resolution ----------------------------------------------------------------


def resolve_python(spec: str, src_dir: str, index) -> str | None:
    if spec.startswith("."):
        dots = len(spec) - len(spec.lstrip("."))
        base = src_dir
        for _ in range(dots - 1):
            base = posixpath.dirname(base)
        bases, mod = [base], spec[dots:].replace(".", "/")
    else:
        bases, mod, d = [], spec.replace(".", "/"), src_dir
        while True:  # try the module relative to every ancestor folder
            bases.append(d)
            if not d:
                break
            d = posixpath.dirname(d)
    for b in bases:
        p = posixpath.join(b, mod) if mod else b
        for c in (p + ".py", p + "/__init__.py"):
            if c.lstrip("/") in index:
                return c.lstrip("/")
    return None


def resolve_imports(files, index, packages, module_of) -> dict[tuple[str, str], str]:
    """(source file, target file or Go package dir) -> confidence."""
    go_mods = [(p["path"], p["name"]) for p in packages if p["ecosystem"] == "go" and p["name"]]
    go_dirs = {posixpath.dirname(f["path"]) for f in files if f["path"].endswith(".go")}
    java_index: dict[str, str] = {}
    ns_modules: dict[str, dict[str, str]] = defaultdict(dict)  # C# namespace -> {module: a file}
    for f in files:
        if f["path"].endswith((".java", ".kt")):
            parts = f["path"].split("/")
            for i in range(len(parts)):
                java_index.setdefault("/".join(parts[i:]), f["path"])
        for spec in f.get("imports", []):
            if spec.startswith("namespace:"):
                ns_modules[spec[10:]].setdefault(module_of(f["path"]), f["path"])

    edges: dict[tuple[str, str], str] = {}

    def add(src, dst, conf):
        if src != dst and edges.get((src, dst)) != "confirmed":
            edges[(src, dst)] = conf

    for f in files:
        src, lang = f["path"], f["language"]
        src_dir = posixpath.dirname(src)
        for spec in f.get("imports", []):
            if lang == "Python":
                if hit := resolve_python(spec, src_dir, index):
                    add(src, hit, "confirmed")
            elif lang in ("TypeScript", "JavaScript", "Vue", "Svelte"):
                if spec.startswith("."):
                    p = posixpath.normpath(posixpath.join(src_dir, spec))
                elif spec.startswith(("@/", "~/")) and "src" in src_dir.split("/"):
                    parts = src_dir.split("/")
                    p = "/".join(parts[: len(parts) - parts[::-1].index("src")]) + "/" + spec[2:]
                else:
                    continue  # external package
                cands = [p + e for e in JS_EXTS] + ([p[:-3] + ".ts", p[:-3] + ".tsx"] if p.endswith(".js") else [])
                if hit := next((c for c in cands if c in index), None):
                    add(src, hit, "confirmed")
            elif lang == "Go":
                for pkg_dir, mod_name in go_mods:
                    if spec == mod_name or spec.startswith(mod_name + "/"):
                        sub = spec[len(mod_name) :].lstrip("/")
                        d = posixpath.join(pkg_dir, sub) if pkg_dir != "." else sub
                        if d in go_dirs:
                            add(src, d, "confirmed")
            elif lang in ("Java", "Kotlin"):
                rel = spec.replace(".", "/")
                if hit := java_index.get(rel + ".java") or java_index.get(rel + ".kt"):
                    add(src, hit, "confirmed")
            elif lang == "C#" and spec.startswith("using:"):
                for target in ns_modules.get(spec[6:], {}).values():
                    add(src, target, "inferred")
    return edges


def python_calls(files, index) -> list[dict]:
    """Function-level call edges resolved with the Python AST (same file or imported repo modules)."""
    defined = {f["path"]: {s["name"] for s in f.get("symbols", [])} for f in files if f.get("py")}
    out, seen = [], set()
    for f in files:
        py = f.get("py")
        if not py:
            continue
        src, src_dir = f["path"], posixpath.dirname(f["path"])
        for c in py["calls"]:
            head, _, tail = c["name"].partition(".")
            target = sym = None
            if not tail and c["name"] in defined[src]:
                target, sym = src, c["name"]
            elif head in py["imports"]:
                mod, attr = py["imports"][head]
                if attr and not tail:
                    target, sym = resolve_python(mod, src_dir, index), attr
                elif attr:
                    joined = mod + attr if mod.endswith(".") else f"{mod}.{attr}"
                    target, sym = resolve_python(joined, src_dir, index), tail
                    if not target:  # from x import SomeClass; SomeClass.method()
                        target, sym = resolve_python(mod, src_dir, index), f"{attr}.{tail}"
                else:
                    target, sym = resolve_python(mod, src_dir, index), tail
            if target and sym in defined.get(target, ()):
                key = (src, c["caller"], target, sym)
                if key not in seen:
                    seen.add(key)
                    out.append(
                        {
                            "from": f"{src}::{c['caller']}",
                            "to": f"{target}::{sym}",
                            "line": c["line"],
                            "confidence": "confirmed",
                            "method": "python-ast",
                        }
                    )
    return out[:8000]


# ---- graph algorithms --------------------------------------------------------------------------


def strongly_connected(nodes, adj) -> list[list[str]]:
    """Tarjan's algorithm (iterative); returns components with more than one node (dependency cycles)."""
    index_of, low, on_stack, stack, comps, counter = {}, {}, set(), [], [], [0]
    for start in nodes:
        if start in index_of:
            continue
        work = [(start, iter(adj.get(start, ())))]
        index_of[start] = low[start] = counter[0]
        counter[0] += 1
        stack.append(start)
        on_stack.add(start)
        while work:
            node, it = work[-1]
            nxt = next(it, None)
            if nxt is not None:
                if nxt not in index_of:
                    index_of[nxt] = low[nxt] = counter[0]
                    counter[0] += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter(adj.get(nxt, ()))))
                elif nxt in on_stack:
                    low[node] = min(low[node], index_of[nxt])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index_of[node]:
                    comp = []
                    while True:
                        w = stack.pop()
                        on_stack.discard(w)
                        comp.append(w)
                        if w == node:
                            break
                    if len(comp) > 1:
                        comps.append(sorted(comp))
    return sorted(comps, key=len, reverse=True)


# ---- main --------------------------------------------------------------------------------------


def analyze(files: list[dict], packages: list[dict], complete: bool = True) -> dict:
    index = {f["path"]: f for f in files}
    mods = pick_modules(files)
    module_of = make_module_of(mods)
    file_edges = resolve_imports(files, index, packages, module_of)
    calls = python_calls(files, index)
    notes: list[str] = [
        "This is static analysis, not a runtime trace. Relationships come from import statements and (for Python) "
        "function calls resolved inside this repository; external packages are not drawn.",
        "Imports made only by test files are excluded from the architecture diagram.",
    ]

    by_module: dict[str, list[dict]] = defaultdict(list)
    for f in files:
        by_module[module_of(f["path"])].append(f)

    endpoints = []
    for f in files:
        for e in f.get("endpoints", []):
            endpoints.append(
                {
                    **e,
                    "file": f["path"],
                    "module": module_of(f["path"]),
                    "id": f"endpoint:{e['method']} {e['path']}@{f['path']}:{e['line']}",
                }
            )
    components = [
        {"role": r["role"], "path": f["path"], "module": module_of(f["path"]), "confidence": r["confidence"], "evidence": r["evidence"]}
        for f in files
        for r in f.get("roles", [])
        if r["role"] in KEY_ROLES
    ]

    modules = []
    for i, path in enumerate(sorted(by_module, key=lambda p: (p == ".", p))):
        mfiles = by_module[path]
        code = [f for f in mfiles if is_code(f)]
        if not code and path == ".":
            continue
        roles = Counter(r["role"] for f in mfiles for r in f.get("roles", []))
        langs = Counter()
        for f in code:
            langs[f["language"]] += f["lines"]
        kind, conf, evidence = classify(path, mfiles, packages, roles)
        modules.append(
            {
                "id": f"m{i}",
                "path": path,
                "name": "(root files)" if path == "." else path,
                "files": len(mfiles),
                "code_files": len(code),
                "lines": sum(f["lines"] for f in code),
                "symbols": sum(len(f.get("symbols", [])) for f in code),
                "test_files": sum(1 for f in mfiles if is_test(f)),
                "languages": [lang for lang, _ in langs.most_common(3)],
                "roles": dict(roles),
                "kind": kind,
                "kind_confidence": conf,
                "kind_evidence": evidence,
                "endpoints": sum(1 for e in endpoints if e["module"] == path),
                "databases": sorted({t for f in mfiles for t in f.get("db", [])}),
                "key_files": [f["path"] for f in sorted(code, key=importance)[:8]],
            }
        )
    mod_by_path = {m["path"]: m for m in modules}

    # module -> module imports (production code only)
    agg: dict[tuple, dict] = {}
    for (src, dst), conf in file_edges.items():
        if is_test(index[src]):
            continue
        a, b = module_of(src), module_of(dst)
        if a == b or a not in mod_by_path or b not in mod_by_path:
            continue
        e = agg.setdefault((a, b), {"from": a, "to": b, "type": "imports", "count": 0, "confidence": "inferred", "evidence": []})
        e["count"] += 1
        if conf == "confirmed":
            e["confidence"] = "confirmed"
        if len(e["evidence"]) < 3:
            e["evidence"].append(f"{src} → {dst}")
    relationships = sorted(agg.values(), key=lambda e: -e["count"])
    if any(f["language"] == "C#" for f in files):
        notes.append(
            "C# dependencies are inferred from `using` directives that match namespaces declared in this "
            "repository; a using directive does not prove a type is actually used."
        )

    # databases
    databases: dict[str, dict] = {}
    for f in files:
        for tech in f.get("db", []):
            d = databases.setdefault(tech, {"tech": tech, "files": [], "modules": set()})
            d["files"].append(f["path"])
            if not is_test(f):
                d["modules"].add(module_of(f["path"]))
    for tech, d in databases.items():
        for m in sorted(d["modules"]):
            if m in mod_by_path:
                relationships.append(
                    {
                        "from": m,
                        "to": f"db:{tech}",
                        "type": "database",
                        "count": len(d["files"]),
                        "confidence": "confirmed",
                        "evidence": [f"{p} imports {tech}" for p in d["files"][:3]],
                    }
                )
    db_list = [{"tech": t, "files": d["files"][:50], "modules": sorted(d["modules"])} for t, d in databases.items()]

    # frontend -> backend over HTTP: inferred from URL literals matching route prefixes
    route_prefixes: dict[str, set] = defaultdict(set)
    for e in endpoints:
        route_prefixes[e["module"]].add(e["path"].strip("/").split("/")[0])
    unmatched = set()
    http_file_edges = []
    for f in files:
        if is_test(f) or not f.get("http_calls"):
            continue
        a = module_of(f["path"])
        for url in f["http_calls"]:
            path = "/" + url.split("://", 1)[1].split("/", 1)[1] if "://" in url and url.count("/") > 2 else url
            seg = path.strip("/").split("/")[0]
            targets = [m for m, segs in route_prefixes.items() if m != a and seg in segs]
            for b in targets:
                e = agg.setdefault(
                    (a, b, "http"),
                    {"from": a, "to": b, "type": "http", "count": 0, "confidence": "inferred", "evidence": [], "label": f"/{seg}"},
                )
                if e["count"] == 0:
                    relationships.append(e)
                e["count"] += 1
                if len(e["evidence"]) < 3:
                    e["evidence"].append(f"{f['path']} calls '{url}'; {b} defines routes under '/{seg}'")
                http_file_edges.append((f["path"], url, b, seg))
            if not targets and not any(seg in segs for segs in route_prefixes.values()):
                unmatched.add(url)
    if unmatched:
        notes.append(
            "HTTP calls with no matching route in this repository (external API, proxy, or a route RepoLens "
            "could not parse): " + ", ".join(sorted(unmatched)[:8])
        )
    if endpoints:
        notes.append(
            "Route paths are read literally from source. Prefixes applied in other files (e.g. "
            "include_router, app.use('/x', router), route groups) are not resolved, so some paths may be partial."
        )
    if any(f.get("symbol_method") == "regex" for f in files):
        notes.append(
            "Symbols for non-Python languages come from regex patterns (labelled 'regex'); they can miss "
            "unusual declarations. Python symbols and calls come from the Python AST."
        )

    graph = build_graph(files, modules, module_of, file_edges, calls, endpoints, databases, relationships, http_file_edges)
    insights = build_insights(files, modules, module_of, file_edges, complete)
    diagrams = {"architecture": architecture_diagram(modules, relationships, db_list)}
    if layers := layer_diagram(files, file_edges, index, any(r["type"] == "http" for r in relationships)):
        diagrams["layers"] = layers
    return {
        "modules": modules,
        "components": components[:3000],
        "endpoints": endpoints[:2000],
        "databases": db_list,
        "relationships": relationships,
        "entrypoints": [c for c in components if c["role"] == "entrypoint"][:100],
        "file_imports": [{"from": s, "to": d, "confidence": c} for (s, d), c in file_edges.items()][:30000],
        "calls": calls,
        "graph": graph,
        "insights": insights,
        "diagrams": diagrams,
        "notes": notes,
    }


def entity_type(f: dict) -> str:
    return {
        "controller": "controller",
        "service": "service",
        "repository": "repository",
        "database": "data_access",
        "model": "model",
        "entrypoint": "entrypoint",
        "api-client": "api_client",
        "ui-component": "component",
    }.get(primary_role(f) or "", "file")


def build_graph(files, modules, module_of, file_edges, calls, endpoints, databases, relationships, http_file_edges) -> dict:
    """Normalized entities/relationships (see chatgpt reference/examples/repository-analysis.schema.json)."""
    entities, rels = [], []
    for m in modules:
        entities.append(
            {
                "id": f"module:{m['path']}",
                "type": "module",
                "name": m["name"],
                "path": m["path"],
                "module": m["path"],
                "kind": m["kind"],
                "confidence": m["kind_confidence"],
                "evidence": [m["kind_evidence"]],
            }
        )
    file_ids = set()
    for f in files:
        if not is_code(f) or is_test(f):
            continue
        role = next((r for r in f.get("roles", []) if r["role"] == primary_role(f)), None)
        file_ids.add(f["path"])
        entities.append(
            {
                "id": f"file:{f['path']}",
                "type": entity_type(f),
                "name": f["path"].rsplit("/", 1)[-1],
                "path": f["path"],
                "module": module_of(f["path"]),
                "line_start": 1,
                "line_end": f["lines"] or None,
                "confidence": role["confidence"] if role else "confirmed",
                "evidence": [role["evidence"]] if role else ["file present"],
                "language": f["language"],
            }
        )
        rels.append(
            {
                "source": f"module:{module_of(f['path'])}",
                "target": f"file:{f['path']}",
                "type": "contains",
                "confidence": "confirmed",
                "evidence": ["directory structure"],
                "method": "filesystem",
            }
        )
    for e in endpoints:
        entities.append(
            {
                "id": e["id"],
                "type": "endpoint",
                "name": f"{e['method']} {e['path']}",
                "path": e["file"],
                "module": e["module"],
                "line_start": e["line"],
                "line_end": e["line"],
                "confidence": "confirmed",
                "evidence": [f"{e['evidence']} at {e['file']}:{e['line']}"],
            }
        )
        if e["file"] in file_ids:
            rels.append(
                {
                    "source": f"file:{e['file']}",
                    "target": e["id"],
                    "type": "exposes",
                    "confidence": "confirmed",
                    "evidence": [f"{e['file']}:{e['line']}"],
                    "method": "route-pattern",
                }
            )
    for tech, d in databases.items():
        entities.append(
            {
                "id": f"database:{tech}",
                "type": "database",
                "name": tech,
                "path": None,
                "module": None,
                "confidence": "confirmed",
                "evidence": [f"imported in {len(d['files'])} file(s)"],
            }
        )
        for p in d["files"]:
            if p in file_ids:
                rels.append(
                    {
                        "source": f"file:{p}",
                        "target": f"database:{tech}",
                        "type": "depends_on",
                        "confidence": "confirmed",
                        "evidence": [f"{p} imports {tech} (read/write direction not determined)"],
                        "method": "import",
                    }
                )
    for (src, dst), conf in file_edges.items():
        if src in file_ids and dst in file_ids:
            rels.append(
                {
                    "source": f"file:{src}",
                    "target": f"file:{dst}",
                    "type": "imports",
                    "confidence": conf,
                    "evidence": [f"import in {src}"],
                    "method": "import",
                }
            )
    call_pairs: dict[tuple, list] = defaultdict(list)
    for c in calls:
        a, b = c["from"].split("::")[0], c["to"].split("::")[0]
        if a != b and a in file_ids and b in file_ids:
            call_pairs[(a, b)].append(f"{c['from'].split('::')[1]} → {c['to'].split('::')[1]} ({a}:{c['line']})")
    for (a, b), ev in call_pairs.items():
        rels.append(
            {
                "source": f"file:{a}",
                "target": f"file:{b}",
                "type": "calls",
                "confidence": "confirmed",
                "evidence": ev[:5],
                "count": len(ev),
                "method": "python-ast",
            }
        )
    for r in relationships:
        if r["type"] == "imports":
            rels.append(
                {
                    "source": f"module:{r['from']}",
                    "target": f"module:{r['to']}",
                    "type": "depends_on",
                    "count": r["count"],
                    "confidence": r["confidence"],
                    "evidence": r["evidence"],
                    "method": "import",
                }
            )
        elif r["type"] == "http":
            rels.append(
                {
                    "source": f"module:{r['from']}",
                    "target": f"module:{r['to']}",
                    "type": "calls",
                    "count": r["count"],
                    "confidence": "inferred",
                    "evidence": r["evidence"],
                    "method": "url-literal-match",
                }
            )
        elif r["type"] == "database":
            rels.append(
                {
                    "source": f"module:{r['from']}",
                    "target": f"database:{r['to'][3:]}",
                    "type": "depends_on",
                    "count": r["count"],
                    "confidence": "confirmed",
                    "evidence": r["evidence"],
                    "method": "import",
                }
            )
    for src, url, mod, seg in http_file_edges:
        if src in file_ids:
            rels.append(
                {
                    "source": f"file:{src}",
                    "target": f"module:{mod}",
                    "type": "calls",
                    "confidence": "inferred",
                    "evidence": [f"calls '{url}', matches routes under '/{seg}'"],
                    "method": "url-literal-match",
                }
            )
    for i, r in enumerate(rels):
        r["id"] = f"r{i}"
    return {"entities": entities, "relationships": rels}


def build_insights(files, modules, module_of, file_edges, complete: bool) -> dict:
    index = {f["path"]: f for f in files}
    prod = {(s, d) for (s, d), c in file_edges.items() if c == "confirmed" and s in index and not is_test(index[s])}
    fan_out, fan_in = Counter(s for s, _ in prod), Counter(d for _, d in prod)
    touched_by_anything = {s for s, _ in file_edges} | {d for _, d in file_edges}
    adj: dict[str, list] = defaultdict(list)
    for s, d in prod:
        adj[s].append(d)
    file_cycles = strongly_connected(sorted(adj), adj)
    madj: dict[str, set] = defaultdict(set)
    for s, d in prod:
        a, b = module_of(s), module_of(d)
        if a != b:
            madj[a].add(b)
    module_cycles = strongly_connected(sorted(madj), {k: sorted(v) for k, v in madj.items()})
    orphans = None
    if complete:
        orphans = [
            f["path"]
            for f in files
            if is_code(f)
            and f["language"] in ORPHAN_LANGS
            and not is_test(f)
            and f["path"] not in touched_by_anything
            and not NOT_ORPHAN.search(f["path"])
            and not any(r["role"] in ("entrypoint",) for r in f.get("roles", []))
        ][:200]
    hot = lambda c: [{"path": p, "count": n} for p, n in c.most_common(15)]
    return {
        "fan_in": hot(fan_in),
        "fan_out": hot(fan_out),
        "largest_files": [{"path": f["path"], "lines": f["lines"]} for f in sorted(files, key=lambda f: -f["lines"]) if is_code(f)][:15],
        "file_cycles": [c[:30] for c in file_cycles[:20]],
        "module_cycles": module_cycles[:10],
        "orphan_candidates": orphans,
        "orphan_note": (
            "Files in Python/JS/TS/Java/Kotlin that no other file imports and that import nothing from the repo. "
            "They may still be loaded dynamically, by configuration, or by a framework."
        )
        if complete
        else "Not computed: the scan was incomplete, so missing importers could be outside the scanned set.",
        "test_ratio": [{"module": m["path"], "code_files": m["code_files"], "test_files": m["test_files"]} for m in modules],
        "skipped_files": [{"path": f["path"], "reason": f["skipped"]} for f in files if f.get("skipped")][:300],
    }


def classify(path: str, mfiles: list[dict], packages: list[dict], roles: Counter) -> tuple[str, str, str]:
    leaf = path.rsplit("/", 1)[-1].lower()
    if leaf in TEST_DIRS:
        return "tests", "confirmed", "test folder"
    if leaf in ("docs", "doc", "documentation"):
        return "docs", "confirmed", "documentation folder"
    own = [
        p
        for p in packages
        if p["path"] != "." and path != "." and (p["path"] == path or p["path"].startswith(path + "/") or path.startswith(p["path"] + "/"))
    ]
    fe = [p for p in own if p["kind"] in ("frontend", "fullstack")]
    be = [p for p in own if p["kind"] in ("backend", "fullstack")]
    fw = lambda ps, cat: ", ".join(sorted({f["name"] for p in ps for f in p["frameworks"] if f["category"] == cat}))
    if fe and (be or roles.get("controller")):
        return "fullstack", "confirmed", f"manifest declares {fw(fe, 'frontend')} and backend code"
    if fe:
        return "frontend", "confirmed", f"{fe[0]['manifests'][0]} declares {fw(fe, 'frontend')}"
    if be:
        return "backend", "confirmed", f"{be[0]['manifests'][0]} declares {fw(be, 'backend')}"
    code = sum(1 for f in mfiles if is_code(f))
    if roles.get("controller"):
        return "backend", "confirmed", f"{roles['controller']} file(s) define HTTP routes/handlers"
    if code and roles.get("ui-component", 0) / code >= 0.3:
        return "frontend", "inferred", f"{roles['ui-component']} of {code} code files render UI"
    if roles.get("service") or roles.get("repository") or roles.get("database"):
        return "backend", "inferred", "contains services or data-access code"
    if any(p["kind"] == "cli" for p in own) or (path == "." and any(p["kind"] == "cli" for p in packages)):
        return "cli", "inferred", "CLI framework dependency"
    if leaf in ("cmd", "scripts", "tools", "bin"):
        return "cli", "inferred", f"folder named '{leaf}'"
    return "shared", "inferred", "no frontend/backend markers found"


# ---- Mermaid -----------------------------------------------------------------------------------


def esc(text: str) -> str:
    return str(text).replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;")


def architecture_diagram(modules: list[dict], relationships: list[dict], dbs: list[dict]) -> str:
    shown = [m for m in modules if m["code_files"] and m["kind"] not in ("tests", "docs")]
    ids = {m["path"]: m["id"] for m in shown}
    lines = ["flowchart TB"]  # TB keeps unconnected modules side by side instead of one tall column
    for kind, label in KIND_LABELS.items():
        group = [m for m in shown if m["kind"] == kind]
        if not group:
            continue
        lines.append(f'  subgraph g_{kind}["{label}"]')
        for m in group:
            lang = m["languages"][0] if m["languages"] else ""
            mark = "" if m["kind_confidence"] == "confirmed" else " (?)"
            lines.append(f'    {m["id"]}["{esc(m["name"])}{mark}<br/>{esc(lang)} · {m["code_files"]} files"]')
        lines.append("  end")
    db_ids = {d["tech"]: f"db{i}" for i, d in enumerate(dbs)}
    for tech, did in db_ids.items():
        lines.append(f'  {did}[("{esc(tech)}")]')
    edges = 0
    for r in relationships:
        if edges >= MAX_DIAGRAM_EDGES:
            lines.append(f"  %% {len(relationships) - edges} more relationships omitted")
            break
        a = ids.get(r["from"])
        b = db_ids.get(r["to"][3:]) if r["to"].startswith("db:") else ids.get(r["to"])
        if not a or not b:
            continue
        if r["type"] == "imports":
            label = f"imports ×{r['count']}" if r["confidence"] == "confirmed" else f"uses ×{r['count']} (inferred)"
        elif r["type"] == "http":
            label = f"HTTP {r.get('label', '')} (inferred)"
        else:
            label = "uses"
        arrow = "-->" if r["confidence"] == "confirmed" else "-.->"
        lines.append(f'  {a} {arrow}|"{esc(label)}"| {b}')
        edges += 1
    if len(lines) == 1:
        lines.append('  empty["No source modules detected"]')
    return "\n".join(lines)


def layer_diagram(files, file_edges, index, has_http: bool) -> str | None:
    counts = Counter(r for f in files if not is_test(f) and (r := primary_role(f)))
    edges: Counter = Counter()
    for (src, dst), conf in file_edges.items():
        if conf != "confirmed" or dst not in index or is_test(index[src]):
            continue
        a, b = primary_role(index[src]), primary_role(index[dst])
        if a and b and a != b:
            edges[(a, b)] += 1
    if not edges:
        return None
    nid = lambda r: "L_" + r.replace("-", "_")
    used = {r for pair in edges for r in pair} | (
        {"api-client", "controller"} if has_http and counts["api-client"] and counts["controller"] else set()
    )
    lines = ["flowchart TD"]
    for r in ROLE_PRIORITY:
        if r in used:
            lines.append(f'  {nid(r)}["{ROLE_LABELS[r]}<br/>{counts[r]} files"]')
    for (a, b), n in edges.most_common(40):
        lines.append(f'  {nid(a)} -->|"{n}"| {nid(b)}')
    if "api-client" in used and "controller" in used and has_http:
        lines.append(f'  {nid("api-client")} -.->|"HTTP (inferred)"| {nid("controller")}')
    return "\n".join(lines)

"""Documentation center: grounded Markdown generation, editable storage under OUTPUT_DIR, and export.

Docs are written to OUTPUT_DIR/<project id>/ (never into the scanned repository). Deterministic content is
built from the scan; when a real provider is active the prose sections come from the model, and RepoLens
always adds the evidence tables and diagrams itself.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .ai import ProviderError
from .ai.prompt_templates import DOC_OUTPUT_FORMAT, DOC_SYSTEM, SECTION_KEYS, SECTIONS
from .config import OUTPUT_DIR
from .security import read_safe_text

DOCS = {  # document -> AI sections it uses
    "README.md": ["overview", "modules", "execution_flow"],
    "ARCHITECTURE.md": ["architecture", "execution_flow"],
    "INSTALLATION.md": ["installation", "development_setup", "configuration"],
    "API_REFERENCE.md": ["api"],
    "DEVELOPMENT_GUIDE.md": ["development_setup", "execution_flow"],
    "MODULES.md": ["modules"],
    "DEPENDENCIES.md": [],
    "CONTRIBUTING.md": [],
}
DOC_TITLES = {
    "README.md": "README",
    "ARCHITECTURE.md": "Architecture Guide",
    "INSTALLATION.md": "Installation Guide",
    "API_REFERENCE.md": "API Reference",
    "DEVELOPMENT_GUIDE.md": "Development Guide",
    "MODULES.md": "Module Documentation",
    "DEPENDENCIES.md": "Dependencies",
    "CONTRIBUTING.md": "Contributing",
}
DIAGRAMS = {"diagrams/architecture.mmd", "diagrams/layers.mmd"}


class DocError(ValueError):
    pass


class DocMissing(DocError):
    """A valid document that has not been generated yet (HTTP 404)."""


# ---- storage -----------------------------------------------------------------------------------


def out_dir(pid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", pid):
        raise DocError("Unknown project")
    return OUTPUT_DIR / pid


def check_name(name: str) -> str:
    if name not in DOCS and name not in DIAGRAMS:
        raise DocError(f"Unknown document: {name}")
    return name


def read_meta(pid: str) -> dict | None:
    try:
        return json.loads((out_dir(pid) / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_file(pid: str, name: str, content: str) -> None:
    path = out_dir(pid) / check_name(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def list_docs(pid: str) -> dict:
    meta = read_meta(pid)
    base = out_dir(pid)
    docs = [
        {"name": n, "title": DOC_TITLES.get(n, n), "exists": (base / n).is_file(), "edited_at": (meta or {}).get("edited", {}).get(n)}
        for n in [*DOCS, *sorted(DIAGRAMS)]
        if n in DOCS or (base / n).is_file()
    ]
    return {"meta": meta, "documents": docs, "output_dir": str(base)}


def get_doc(pid: str, name: str) -> str:
    path = out_dir(pid) / check_name(name)
    if not path.is_file():
        raise DocMissing("Not generated yet. Generate documentation first.")
    return path.read_text(encoding="utf-8")


def save_doc(pid: str, name: str, content: str) -> dict:
    if len(content) > 2_000_000:
        raise DocError("Document too large (2 MB limit).")
    meta = read_meta(pid) or {"edited": {}}
    write_file(pid, name, content)
    meta.setdefault("edited", {})[name] = now()
    (out_dir(pid) / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def export_zip(pid: str, names: list[str] | None = None) -> bytes:
    base = out_dir(pid)
    chosen = [check_name(n) for n in names] if names else [n for n in [*DOCS, *sorted(DIAGRAMS)] if (base / n).is_file()]
    if not chosen:
        raise DocError("Nothing to export. Generate documentation first.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in chosen:
            if (base / n).is_file():
                z.writestr(n, (base / n).read_text(encoding="utf-8"))
    return buf.getvalue()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---- generation --------------------------------------------------------------------------------


def generate_all(pid: str, project: dict, provider) -> dict:
    sections, model, warning, missing = sections_for(project, provider, SECTION_KEYS)
    files = assemble(project, sections, provider.label)
    for name, content in files.items():
        write_file(pid, name, content)
    meta = {
        "provider": provider.name,
        "model": model,
        "label": provider.label,
        "generated_at": now(),
        "analysis_id": project.get("analysis_id"),
        "missing_sections": missing,
        "warning": warning,
        "edited": {},
        "sent_to_provider": not provider.is_mock,
    }
    (out_dir(pid) / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def regenerate_doc(project: dict, name: str, provider) -> str:
    """Fresh content for one document (not saved; the editor decides what to keep)."""
    check_name(name)
    if name in DIAGRAMS:
        key = "architecture" if name.endswith("architecture.mmd") else "layers"
        return project["analysis"]["diagrams"].get(key, "") + "\n"
    sections, _, _, _ = sections_for(project, provider, DOCS[name])
    return assemble(project, sections, provider.label)[name]


def sections_for(project: dict, provider, keys: list[str]) -> tuple[dict, str, str | None, list[str]]:
    fallback = mock_sections(project)
    if provider.is_mock or not keys:
        return fallback, provider.model, None, []
    gen = provider.generate(DOC_SYSTEM, [{"role": "user", "content": build_context(project, keys)}], max_tokens=64000)
    sections = parse_sections(gen.text)
    if not sections:
        raise ProviderError("malformed", "The model response contained no recognizable documentation sections.")
    missing = [k for k in keys if not sections.get(k, "").strip()]
    for k in SECTION_KEYS:
        if k not in sections or not sections[k].strip():
            note = "\n\n_This section was not returned by the AI and was filled from static analysis._" if k in missing else ""
            sections[k] = fallback[k] + note
    warning = "The AI response hit the output limit; later sections may be incomplete." if gen.stop_reason == "max_tokens" else None
    return sections, gen.model, warning, missing


# ---- AI context --------------------------------------------------------------------------------


def excerpt(project: dict, rel: str, limit: int) -> str | None:
    text = read_safe_text(Path(project["root_path"]), rel)
    if text is None:
        return None
    if rel.rsplit("/", 1)[-1].lower().startswith(".env"):  # example env files: variable names only
        return "\n".join(ln.split("=", 1)[0] + "=" for ln in text.splitlines() if "=" in ln and not ln.lstrip().startswith("#"))
    return text if len(text) <= limit else text[:limit] + f"\n... [truncated, {len(text) - limit} more characters]"


def env_var_names(project: dict) -> list[str]:
    names: list[str] = []
    for c in project["config_files"]:
        if c["path"].rsplit("/", 1)[-1].lower() in (".env.example", ".env.sample", ".env.template"):
            text = excerpt(project, c["path"], 20000) or ""
            names += [line[:-1] for line in text.splitlines() if line.endswith("=") and line[:-1].strip()]
    return sorted(set(names))


def facts_for_ai(project: dict) -> dict:
    a = project["analysis"]
    return {
        "name": project["name"],
        "stats": project["stats"],
        "project_types": project["project_types"],
        "languages": project["languages"],
        "frameworks": project["frameworks"],
        "packages": [
            {
                **{k: p[k] for k in ("path", "ecosystem", "kind", "name", "manifests", "scripts", "meta")},
                "dependencies": p["dependencies"][:40],
                "dev_dependencies": p["dev_dependencies"][:25],
            }
            for p in project["packages"]
        ],
        "config_files": project["config_files"][:80],
        "modules": [
            {
                k: m[k]
                for k in (
                    "path",
                    "kind",
                    "kind_confidence",
                    "kind_evidence",
                    "code_files",
                    "lines",
                    "languages",
                    "roles",
                    "endpoints",
                    "databases",
                    "key_files",
                )
            }
            for m in a["modules"]
        ],
        "endpoints": [{k: e.get(k) for k in ("method", "path", "file", "handler", "auth")} for e in a["endpoints"][:200]],
        "databases": [{"tech": d["tech"], "modules": d["modules"], "files": d["files"][:5]} for d in a["databases"]],
        "relationships": [
            {**{k: r[k] for k in ("from", "to", "type", "count", "confidence")}, "evidence": r["evidence"][:2]}
            for r in a["relationships"][:60]
        ],
        "entrypoints": [{"path": c["path"], "evidence": c["evidence"], "confidence": c["confidence"]} for c in a["entrypoints"][:20]],
        "env_vars_from_examples": env_var_names(project),
        "analysis_notes": a["notes"],
    }


def directory_tree(project: dict, max_lines: int = 250, depth: int = 4) -> str:
    counts: dict[str, int] = {}
    for f in project["files"]:
        parts = f["path"].split("/")[:-1]
        for i in range(1, min(len(parts), depth) + 1):
            key = "/".join(parts[:i])
            counts[key] = counts.get(key, 0) + 1
    lines = [f"{'  ' * k.count('/')}{k.rsplit('/', 1)[-1]}/ ({n} files)" for k, n in sorted(counts.items())]
    root_files = [f["path"] for f in project["files"] if "/" not in f["path"]]
    out = ["(root files) " + ", ".join(root_files[:40])] + lines[:max_lines]
    if len(lines) > max_lines:
        out.append(f"... {len(lines) - max_lines} more folders")
    return "\n".join(out)


def pick_excerpts(project: dict, budget: int = 150_000) -> list[tuple[str, str]]:
    a = project["analysis"]
    wanted: list[tuple[str, int]] = []
    readme = next((f["path"] for f in project["files"] if f["path"].lower() in ("readme.md", "readme.rst", "readme.txt")), None)
    if readme:
        wanted.append((readme, 6000))
    for c in project["config_files"]:
        name = c["path"].rsplit("/", 1)[-1].lower()
        if name in ("package.json", "pyproject.toml", "go.mod", "cargo.toml", "pom.xml", "gemfile", "composer.json") or re.match(
            r"requirements.*\.txt$|.*\.csproj$|dockerfile|docker-compose|compose\.ya?ml|makefile|\.env\.(example|sample|template)$|"
            r"appsettings\.json$|vite\.config|next\.config|application\.(properties|ya?ml)$",
            name,
        ):
            wanted.append((c["path"], 3000))
    wanted += [(c["path"], 3000) for c in project["config_files"] if c["path"].startswith(".github/workflows/")][:3]
    entry = sorted(a["entrypoints"], key=lambda c: c["confidence"] != "confirmed")
    wanted += [(c["path"], 4000) for c in entry[:8]]
    by_file: dict[str, int] = {}
    for e in a["endpoints"]:
        by_file[e["file"]] = by_file.get(e["file"], 0) + 1
    wanted += [(p, 3500) for p in sorted(by_file, key=lambda p: -by_file[p])[:8]]
    for role in ("service", "repository", "database", "api-client"):
        wanted += [(c["path"], 2000) for c in a["components"] if c["role"] == role and c["confidence"] == "confirmed"][:4]
    for m in a["modules"]:
        wanted += [(p, 1500) for p in m["key_files"][:2]]

    seen, out, used = set(), [], 0
    for rel, limit in wanted:
        if rel in seen or used >= budget:
            continue
        seen.add(rel)
        text = excerpt(project, rel, min(limit, budget - used))
        if text:
            out.append((rel, text))
            used += len(text)
    return out


def build_context(project: dict, keys: list[str] = SECTION_KEYS) -> str:
    excerpts = "\n\n".join(f'<file path="{rel}">\n{text}\n</file>' for rel, text in pick_excerpts(project))
    sections = "\n".join(f"=== SECTION: {k} ===\n({desc})" for k, _, desc in SECTIONS if k in keys)
    return (
        f"<facts>\n{json.dumps(facts_for_ai(project), indent=1, default=str)}\n</facts>\n\n"
        f"<directory_tree>\n{directory_tree(project)}\n</directory_tree>\n\n"
        f"<file_excerpts>\n{excerpts}\n</file_excerpts>\n\n" + DOC_OUTPUT_FORMAT.format(sections=sections)
    )


def parse_sections(text: str) -> dict[str, str]:
    parts = re.split(r"^=== SECTION: (\w+) ===[ \t]*$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2) if parts[i].strip() in SECTION_KEYS}


# ---- deterministic writer (mock provider and evidence tables) ----------------------------------


def table(headers: list[str], rows: list[list]) -> str:
    cell = lambda v: str(v if v not in (None, "") else "—").replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def conf_tag(conf: str) -> str:
    return "" if conf == "confirmed" else " *(inferred)*"


def first_paragraph(project: dict) -> str | None:
    readme = next((f["path"] for f in project["files"] if f["path"].lower() == "readme.md"), None)
    text = excerpt(project, readme, 8000) if readme else None
    for block in re.split(r"\n\s*\n", text or ""):
        block = block.strip()
        if block and not block.startswith(("#", "<", "[!", "!", "```", "|", "---", ">")) and len(block) > 40:
            return block[:600]
    return None


def install_commands(project: dict) -> list[tuple[str, str, list[str]]]:
    names = {f["path"] for f in project["files"]}
    out = []
    for p in project["packages"]:
        d = p["path"]
        has = lambda n, d=d: (n if d == "." else f"{d}/{n}") in names
        cd = [] if d == "." else [f'cd "{d}"']
        eco = p["ecosystem"]
        if eco == "node":
            tool = (
                "pnpm install"
                if has("pnpm-lock.yaml")
                else "yarn install"
                if has("yarn.lock")
                else "bun install"
                if has("bun.lockb") or has("bun.lock")
                else "npm ci"
                if has("package-lock.json")
                else "npm install"
            )
            out.append((d, eco, cd + [tool]))
        elif eco == "python":
            cmds = cd + ["python -m venv .venv", "# Windows: .venv\\Scripts\\activate   macOS/Linux: source .venv/bin/activate"]
            if has("uv.lock"):
                cmds = cd + ["uv sync"]
            elif has("poetry.lock"):
                cmds = cd + ["poetry install"]
            else:
                reqs = [m.rsplit("/", 1)[-1] for m in p["manifests"] if re.match(r"requirements.*\.txt$", m.rsplit("/", 1)[-1])]
                cmds += [f"pip install -r {r}" for r in sorted(reqs)] or ["pip install -e ."]
            out.append((d, eco, cmds))
        elif eco == "go":
            out.append((d, eco, cd + ["go mod download", "go build ./..."]))
        elif eco == "dotnet":
            out.append((d, eco, cd + ["dotnet restore", "dotnet build"]))
        elif eco == "java":
            out.append((d, eco, cd + (["./gradlew build"] if any("gradle" in m for m in p["manifests"]) else ["mvn install"])))
        elif eco == "rust":
            out.append((d, eco, cd + ["cargo build"]))
        elif eco == "ruby":
            out.append((d, eco, cd + ["bundle install"]))
        elif eco == "php":
            out.append((d, eco, cd + ["composer install"]))
    return out


PREREQS = {
    "node": "Node.js (with npm)",
    "python": "Python 3",
    "go": "Go",
    "dotnet": ".NET SDK",
    "java": "JDK (Java)",
    "rust": "Rust toolchain (cargo)",
    "ruby": "Ruby + Bundler",
    "php": "PHP + Composer",
}


def prerequisites(project: dict) -> list[str]:
    out = []
    for eco in dict.fromkeys(p["ecosystem"] for p in project["packages"]):
        if eco not in PREREQS:
            continue
        versions = sorted(
            {
                str(v)
                for p in project["packages"]
                if p["ecosystem"] == eco
                for k, v in p["meta"].items()
                if k in ("go", "requires-python", "engines", "target_framework")
            }
        )
        out.append(PREREQS[eco] + (f" — manifest requires: {', '.join(versions)}" if versions else ""))
    if any(f["name"] == "Docker" for f in project["frameworks"]):
        out.append("Docker (optional, a Dockerfile is present)")
    return out


def test_commands(project: dict) -> list[str]:
    files = project["files"]
    is_test = lambda f: any(r["role"] == "test" for r in f["roles"])
    out = []
    if any(f["path"].endswith(".py") and is_test(f) for f in files):
        out.append("`pytest` (Python test files found)")
    if any(f["path"].endswith("_test.go") for f in files):
        out.append("`go test ./...` (Go test files found)")
    for p in project["packages"]:
        if "test" in p["scripts"]:
            out.append(f"`npm test` in `{p['path']}` (runs `{p['scripts']['test']}`)")
    return out


def mock_sections(project: dict) -> dict[str, str]:
    a = project["analysis"]
    s = project["stats"]
    langs = ", ".join(f"{lang['name']} ({lang['percent']}%)" for lang in project["languages"][:4]) or "no recognised language"
    mods = [m for m in a["modules"] if m["kind"] not in ("tests", "docs") and m["code_files"]]
    by_cat: dict[str, list[str]] = {}
    for fw in project["frameworks"]:
        by_cat.setdefault(fw["category"], []).append(fw["name"])
    sections: dict[str, str] = {}

    para = first_paragraph(project)
    sections["overview"] = "\n\n".join(
        filter(
            None,
            [
                f"**{project['name']}** is detected as: {'; '.join(project['project_types'])}. "
                f"It contains {s['code_files']} source files ({s['code_lines']:,} lines of code) written mainly in {langs}, "
                f"organised into {len(mods)} module(s).",
                f"From the existing README:\n\n> {para}" if para else None,
                "**Tech stack**\n\n" + "\n".join(f"- **{cat.title()}:** {', '.join(names)}" for cat, names in by_cat.items())
                if by_cat
                else None,
            ],
        )
    )

    rel_lines = []
    for r in a["relationships"][:25]:
        target = r["to"][3:] + " (data store)" if r["to"].startswith("db:") else f"`{r['to']}`"
        verb = {
            "imports": f"imports code from ({r['count']} import links)",
            "http": f"calls over HTTP {r.get('label', '')}",
            "database": "uses",
        }[r["type"]]
        rel_lines.append(f"- `{r['from']}` {verb} {target}{conf_tag(r['confidence'])}")
    groups = []
    for kind in ("frontend", "fullstack", "backend", "cli", "shared"):
        ms = [m for m in mods if m["kind"] == kind]
        if ms:
            groups.append(f"- **{kind.title()}:** " + ", ".join(f"`{m['path']}`{conf_tag(m['kind_confidence'])}" for m in ms))
    sections["architecture"] = "\n\n".join(
        filter(
            None,
            [
                "The repository is split into the following parts (grouped by detected role):",
                "\n".join(groups),
                "**Relationships found by static analysis**\n\n" + "\n".join(rel_lines)
                if rel_lines
                else "No cross-module relationships could be confirmed from import statements.",
                f"**Data stores:** {', '.join(d['tech'] for d in a['databases'])}" if a["databases"] else None,
            ],
        )
    )

    blocks = []
    for m in mods:
        roles = ", ".join(f"{n} {r}" for r, n in sorted(m["roles"].items(), key=lambda x: -x[1])) or "no specific roles detected"
        blocks.append(
            "\n".join(
                [
                    f"### `{m['path']}`",
                    f"- **Kind:** {m['kind']}{conf_tag(m['kind_confidence'])} — {m['kind_evidence']}",
                    f"- **Size:** {m['code_files']} source files, {m['lines']:,} lines ({', '.join(m['languages'])})",
                    f"- **Detected roles:** {roles}",
                    *([f"- **HTTP endpoints:** {m['endpoints']}"] if m["endpoints"] else []),
                    *([f"- **Databases:** {', '.join(m['databases'])}"] if m["databases"] else []),
                    "- **Key files:** " + ", ".join(f"`{p}`" for p in m["key_files"][:6]),
                ]
            )
        )
    sections["modules"] = "\n\n".join(blocks) or "No source modules were detected."

    inst = [f"**{PREREQS.get(eco, eco)} — `{d}`**\n\n```bash\n" + "\n".join(cmds) + "\n```" for d, eco, cmds in install_commands(project)]
    sections["installation"] = (
        ("Commands are derived from the manifests and lockfiles RepoLens found; RepoLens did not run them.\n\n" + "\n\n".join(inst))
        if inst
        else "No dependency manifests were found, so installation steps could not be derived."
    )

    dev = []
    for p in project["packages"]:
        if p["scripts"] and p["ecosystem"] == "node":
            cd = "" if p["path"] == "." else f'cd "{p["path"]}" && '
            rows = [[f"`{cd}npm run {k}`", f"`{v}`"] for k, v in list(p["scripts"].items())[:12]]
            dev.append(f"**Scripts in `{p['path']}/package.json`**\n\n" + table(["Command", "Runs"], rows))
        elif p["scripts"]:
            dev.append(f"**Console scripts declared in `{p['manifests'][0]}`:** " + ", ".join(f"`{k}`" for k in p["scripts"]))
    for e in a["entrypoints"][:8]:
        path = e["path"]
        if path.endswith(".go"):
            dev.append(f"- Run `{path}`: `go run ./{path.rsplit('/', 1)[0] if '/' in path else '.'}` *(inferred)*")
        elif path.endswith(".py"):
            dev.append(f"- Run `{path}`: `python {path}` *(inferred — {e['evidence']})*")
    if "FastAPI" in {f["name"] for f in project["frameworks"]}:
        dev.append(
            "- FastAPI apps are usually served with `uvicorn <module>:app --reload` *(inferred; check the entry point for the app object)*"
        )
    if tests := test_commands(project):
        dev.append("**Tests:** " + "; ".join(tests))
    env = env_var_names(project)
    if env:
        dev.append("**Environment variables (from example env files):** " + ", ".join(f"`{n}`" for n in env))
    sections["development_setup"] = "\n\n".join(dev) or "No scripts or entry points were detected."

    flow = []
    if a["entrypoints"]:
        flow.append(
            "**Entry points**\n\n"
            + "\n".join(f"- `{e['path']}` — {e['evidence']}{conf_tag(e['confidence'])}" for e in a["entrypoints"][:10])
        )
    if any(r["type"] == "http" for r in a["relationships"]) or a["endpoints"]:
        steps = []
        if any(r["type"] == "http" for r in a["relationships"]):
            steps.append("The frontend issues HTTP requests to the backend *(inferred from URL literals matching route prefixes)*.")
        steps.append("A route handler (controller) receives the request; see API_REFERENCE.md for each handler.")
        if a.get("calls"):
            steps.append("Handlers call functions in other files (resolved from the Python AST; see Execution Flows in RepoLens).")
        if "layers" in a["diagrams"]:
            steps.append("Files depend on each other along the layers shown in ARCHITECTURE.md (confirmed by imports).")
        if a["databases"]:
            steps.append(f"Data access code uses {', '.join(d['tech'] for d in a['databases'])}.")
        steps.append("The handler returns the response.")
        flow.append(
            "**Request lifecycle (static reading, not a runtime trace)**\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(steps, 1))
        )
    sections["execution_flow"] = "\n\n".join(flow) or "No entry points could be detected, so the execution flow is unknown."

    if a["endpoints"]:
        rows = [
            [e["method"], f"`{e['path']}`", f"`{e['handler']}`" if e.get("handler") else "—", f"`{e['file']}:{e['line']}`"]
            for e in a["endpoints"][:200]
        ]
        more = f"\n\n_{len(a['endpoints']) - 200} more endpoints not shown._" if len(a["endpoints"]) > 200 else ""
        sections["api"] = (
            f"{len(a['endpoints'])} route definitions were found in source:\n\n"
            + table(["Method", "Path", "Handler", "Defined in"], rows)
            + more
        )
    else:
        sections["api"] = "No HTTP route definitions were detected in this repository."

    cfg = [[f"`{c['path']}`", c["description"]] for c in project["config_files"][:60]]
    sections["configuration"] = (table(["File", "Purpose"], cfg) if cfg else "No configuration files were detected.") + (
        "\n\n**Environment variables:** " + ", ".join(f"`{n}`" for n in env) if env else ""
    )
    return sections


# ---- assembly ----------------------------------------------------------------------------------


def assemble(project: dict, sections: dict[str, str], source_label: str) -> dict[str, str]:
    a = project["analysis"]
    s = project["stats"]
    ins = a["insights"]
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    banner = (
        f"> Generated by RepoLens on {date} using {source_label}. Items marked *(inferred)* or *(?)* are heuristic "
        f"findings that static analysis could not confirm; verify them before relying on them."
    )
    head = lambda name: f"# {project['name']} — {DOC_TITLES[name]}\n\n{banner}"
    glance = table(
        ["Metric", "Value"],
        [
            ["Source files", f"{s['code_files']:,} ({s['code_lines']:,} lines)"],
            ["Languages", ", ".join(f"{lang['name']} {lang['percent']}%" for lang in project["languages"][:5])],
            ["Frameworks & tools", ", ".join(f["name"] for f in project["frameworks"])],
            ["Project type", "; ".join(project["project_types"])],
            ["Modules", str(len(a["modules"]))],
            ["HTTP endpoints", str(len(a["endpoints"]))],
        ],
    )
    doc_index = "\n".join(f"- [{n}]({n}) — {DOC_TITLES[n]}" for n in DOCS if n != "README.md")
    mod_summary = table(
        ["Module", "Kind", "Files", "Languages"],
        [[f"`{m['path']}`", m["kind"] + conf_tag(m["kind_confidence"]), m["code_files"], ", ".join(m["languages"])] for m in a["modules"]],
    )
    files: dict[str, str] = {}
    files["README.md"] = "\n\n".join(
        [
            f"# {project['name']}",
            banner,
            "## Overview",
            sections["overview"],
            "## At a glance",
            glance,
            "## Getting started",
            "See [INSTALLATION.md](INSTALLATION.md) for prerequisites and setup, and "
            "[DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md) for day-to-day development.",
            "## Modules",
            mod_summary,
            "## Execution flow",
            sections["execution_flow"],
            "## Documentation",
            doc_index,
        ]
    )

    mods = table(
        ["Module", "Kind", "Confidence", "Evidence", "Files", "Lines", "Languages"],
        [
            [
                f"`{m['path']}`",
                m["kind"],
                m["kind_confidence"],
                m["kind_evidence"],
                m["code_files"],
                f"{m['lines']:,}",
                ", ".join(m["languages"]),
            ]
            for m in a["modules"]
        ],
    )
    rels = (
        table(
            ["From", "To", "Type", "Count", "Confidence", "Evidence"],
            [
                [f"`{r['from']}`", f"`{r['to']}`", r["type"], r["count"], r["confidence"], "; ".join(r["evidence"][:2])]
                for r in a["relationships"][:80]
            ],
        )
        if a["relationships"]
        else "No cross-module relationships were confirmed."
    )
    comps = [c for c in a["components"] if c["role"] != "api-client"]
    arch = [
        head("ARCHITECTURE.md"),
        "## Architecture overview",
        sections["architecture"],
        "## Architecture diagram",
        f"```mermaid\n{a['diagrams']['architecture']}\n```",
        "Solid arrows are confirmed by import statements resolved inside the repository; dashed arrows are inferred. "
        "A module name followed by (?) has an inferred role.",
    ]
    if "layers" in a["diagrams"]:
        arch += [
            "## Layer diagram",
            "How file roles depend on each other (counts are resolved file-to-file imports):",
            f"```mermaid\n{a['diagrams']['layers']}\n```",
        ]
    arch += [
        "## Modules",
        mods,
        "## Relationships",
        rels,
        "## Components",
        (
            table(
                ["Role", "File", "Confidence", "Evidence"],
                [[c["role"], f"`{c['path']}`", c["confidence"], c["evidence"]] for c in comps[:80]],
            )
            if comps
            else "None detected."
        )
        + (f"\n\n_{len(comps) - 80} more components not shown._" if len(comps) > 80 else ""),
        "## Data stores",
        "\n".join(
            f"- **{d['tech']}** — used in {', '.join(f'`{m}`' for m in d['modules']) or 'tests only'} (read/write direction not determined)"
            for d in a["databases"]
        )
        or "No database integrations were detected.",
        "## Execution flow",
        sections["execution_flow"],
        "## Analysis notes and limitations",
        "\n".join(f"- {n}" for n in a["notes"]),
    ]
    files["ARCHITECTURE.md"] = "\n\n".join(arch)

    prereq = "\n".join(f"- {p}" for p in prerequisites(project)) or "- None could be determined from the manifests."
    files["INSTALLATION.md"] = "\n\n".join(
        [
            head("INSTALLATION.md"),
            "## Prerequisites",
            prereq,
            "## Installation",
            sections["installation"],
            "## Development setup",
            sections["development_setup"],
            "## Configuration",
            sections["configuration"],
            "> [!NOTE]\n> RepoLens never runs repository commands. Verify these steps in your environment.",
        ]
    )

    ep_rows = [
        [
            e["method"],
            f"`{e['path']}`",
            f"`{e['handler']}`" if e.get("handler") else "not detected",
            e.get("auth") or "none detected",
            e.get("request"),
            e.get("response"),
            f"`{e['file']}:{e['line']}`",
            f"{e['evidence']}" + (f" / {e['handler_method']}" if e.get("handler_method") else ""),
        ]
        for e in a["endpoints"][:500]
    ]
    files["API_REFERENCE.md"] = "\n\n".join(
        [
            head("API_REFERENCE.md"),
            "## Overview",
            sections["api"],
            "## Endpoint inventory (static analysis)",
            table(["Method", "Path", "Handler", "Auth hint", "Request (signature)", "Response", "Source", "Detected by"], ep_rows)
            if ep_rows
            else "No endpoints were detected.",
            "Request and response columns show only what is literally in the handler signature or decorator. Auth hints are "
            "pattern matches (middleware names, `[Authorize]`, `Depends(...)`) and should be verified. Handlers detected by "
            "`regex` are pattern-based; `python-ast` handlers come from the parsed syntax tree.",
        ]
    )

    tests = test_commands(project)
    files["DEVELOPMENT_GUIDE.md"] = "\n\n".join(
        [
            head("DEVELOPMENT_GUIDE.md"),
            "## Running the project",
            sections["development_setup"],
            "## How a request flows",
            sections["execution_flow"],
            "## Project layout",
            f"```text\n{directory_tree(project, max_lines=80, depth=2)}\n```",
            "## Testing",
            ("\n".join(f"- {t}" for t in tests) if tests else "No test runner could be identified.")
            + "\n\n"
            + table(
                ["Module", "Source files", "Test files"],
                [[f"`{t['module']}`", t["code_files"], t["test_files"]] for t in ins["test_ratio"]],
            ),
            "## Hotspots worth knowing",
            table(["File", "Imported by (files)"], [[f"`{h['path']}`", h["count"]] for h in ins["fan_in"][:10]])
            if ins["fan_in"]
            else "No import hotspots detected.",
        ]
    )

    blocks = [
        head("MODULES.md"),
        "## Summary",
        mod_summary,
        "## Module details",
        sections["modules"],
        "## Module reference (static analysis)",
    ]
    for m in a["modules"]:
        out_deps = [r for r in a["relationships"] if r["from"] == m["path"]]
        in_deps = [r for r in a["relationships"] if r["to"] == m["path"]]
        eps = [e for e in a["endpoints"] if e["module"] == m["path"]]
        blocks.append(
            "\n".join(
                [
                    f"### `{m['path']}`",
                    f"{m['kind']}{conf_tag(m['kind_confidence'])} — {m['kind_evidence']}. "
                    f"{m['code_files']} source files, {m['symbols']} symbols, "
                    f"{m['test_files']} test files.",
                    "",
                    "- **Depends on:** "
                    + (", ".join(f"`{r['to']}` ({r['type']}{conf_tag(r['confidence'])})" for r in out_deps) or "nothing detected"),
                    "- **Used by:** "
                    + (", ".join(f"`{r['from']}` ({r['type']}{conf_tag(r['confidence'])})" for r in in_deps) or "nothing detected"),
                    "- **Endpoints:** "
                    + (", ".join(f"`{e['method']} {e['path']}`" for e in eps[:12]) + (" …" if len(eps) > 12 else "") if eps else "none"),
                    "- **Key files:** " + ", ".join(f"`{p}`" for p in m["key_files"]),
                ]
            )
        )
    files["MODULES.md"] = "\n\n".join(blocks)

    dep_parts = [head("DEPENDENCIES.md"), "## External dependencies (from manifests)"]
    for p in project["packages"]:
        rows = [[f"`{d}`", "runtime"] for d in p["dependencies"]] + [[f"`{d}`", "development"] for d in p["dev_dependencies"]]
        dep_parts.append(
            f"### `{p['path']}` ({p['ecosystem']}, {', '.join(p['manifests'])})\n\n"
            + (table(["Package", "Type"], rows[:150]) if rows else "No dependencies declared.")
        )
    if not project["packages"]:
        dep_parts.append("No dependency manifests were found.")
    dep_parts += [
        "## Internal module dependencies",
        rels,
        f"```mermaid\n{a['diagrams']['architecture']}\n```",
        "## Dependency cycles",
        ("\n".join(f"- Modules: {' ↔ '.join(f'`{x}`' for x in c)}" for c in ins["module_cycles"]) or "- No module-level cycles.")
        + "\n"
        + (
            "\n".join(f"- Files: {' ↔ '.join(f'`{x}`' for x in c[:8])}" for c in ins["file_cycles"][:10])
            or "- No file-level import cycles."
        ),
        "## Orphan candidates",
        ins["orphan_note"] + "\n\n" + ("\n".join(f"- `{p}`" for p in (ins["orphan_candidates"] or [])[:60]) or "None found."),
    ]
    files["DEPENDENCIES.md"] = "\n\n".join(dep_parts)

    names = {f["path"].rsplit("/", 1)[-1].lower(): f["path"] for f in project["files"]}
    existing = names.get("contributing.md")
    style = [
        c
        for c in project["config_files"]
        if re.search(r"eslint|prettier|editorconfig|ruff|flake8|mypy|pylint|stylecop|golangci", c["path"].lower())
    ]
    scripts = [
        (p["path"], k, v)
        for p in project["packages"]
        for k, v in p["scripts"].items()
        if re.search(r"lint|format|test|check|typecheck|build", k)
    ]
    files["CONTRIBUTING.md"] = "\n\n".join(
        [
            head("CONTRIBUTING.md"),
            f"> [!NOTE]\n> The repository already has its own contributing guide at `{existing}`; "
            "it takes precedence over this generated summary."
            if existing
            else "> [!NOTE]\n> No contributing policy was found in the repository. This guide only lists what RepoLens could detect; "
            "agree branch, review and release rules with the maintainers.",
            "## Getting set up",
            "Follow [INSTALLATION.md](INSTALLATION.md), then [DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md).",
            "## Checks to run before opening a change",
            "\n".join(f"- `{'npm run ' + k}` in `{d}` — runs `{v}`" for d, k, v in scripts[:15])
            + ("\n" if scripts else "")
            + "\n".join(f"- {t}" for t in tests)
            or "No lint/test commands were detected.",
            "## Code style configuration",
            "\n".join(f"- `{c['path']}` — {c['description']}" for c in style) or "No formatter or linter configuration was detected.",
            "## Where things live",
            mod_summary,
        ]
    )

    files["diagrams/architecture.mmd"] = a["diagrams"]["architecture"] + "\n"
    if "layers" in a["diagrams"]:
        files["diagrams/layers.mmd"] = a["diagrams"]["layers"] + "\n"
    return {k: v if v.endswith("\n") else v + "\n" for k, v in files.items()}

"""Ask Your Code: keyword retrieval over the persisted index, then (optionally) a grounded model answer."""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from .ai import ProviderError
from .ai.prompt_templates import CHAT_SYSTEM
from .security import read_safe_text
from .symbols import enclosing_symbol

STOP = set(
    """a an and are as at be by can do does for from how i in is it its me my of on or show tell that the this to
what when where which who why with you your there their them they we our does did get set use used using file files code
project repo repository function functions class""".split()
)
MAX_SNIPPETS, WINDOW, SNIPPET_CHARS = 8, 12, 1800


def stem(t: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if t.endswith(suffix) and len(t) - len(suffix) >= 3:
            return t[: -len(suffix)]
    return t


def terms(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|/[\w/{}:-]+", text)
    out = []
    for w in words:
        parts = re.split(r"_|(?<=[a-z])(?=[A-Z])|/", w)
        for t in [w, *parts]:
            t = t.lower().strip("/")
            if len(t) >= 3 and t not in STOP:
                out += [t, stem(t)]
    return list(dict.fromkeys(out))


def file_matches(f: dict, t: str) -> tuple[int, list[str]]:
    """Points and reasons for one term in one file's index entry; each kind of evidence counts once."""
    points, why = 0, []
    if t in f["path"].lower():
        points += 3
        why.append(f"path matches '{t}'")
    if s := next((s for s in f.get("symbols", []) if t in s["name"].lower()), None):
        points += 4
        why.append(f"symbol {s['name']}")
    if e := next((e for e in f.get("endpoints", []) if t in e["path"].lower()), None):
        points += 4
        why.append(f"route {e['method']} {e['path']}")
    if r := next((r for r in f.get("roles", []) if t in r["role"]), None):
        points += 2
        why.append(f"role {r['role']}")
    if any(t in d.lower() for d in f.get("db", [])):
        points += 3
        why.append("database usage")
    return points, why


def retrieve(project: dict, question: str) -> list[dict]:
    q = terms(question)
    if not q:
        return []
    a = project["analysis"]
    indexed = [f for f in project["files"] if not f.get("skipped") and not f.get("sensitive") and f["language"]]
    groups: dict[str, list[str]] = {}  # "items" and "item" are one query word
    for t in q:
        groups.setdefault(stem(t), []).append(t)
    hits: dict[str, dict] = {}
    for g, variants in groups.items():
        per_file = {}
        for f in indexed:
            best = max((file_matches(f, t) for t in variants), key=lambda m: m[0])
            if best[0]:
                per_file[f["path"]] = best
        hits[g] = per_file
    # rare words ("insert", "database") outweigh words that match half the repository ("item")
    idf = {g: math.log(1 + len(indexed) / (1 + len(h))) for g, h in hits.items()}
    score: Counter = Counter()
    matched: Counter = Counter()
    reasons: dict[str, set] = {}
    for g, per_file in hits.items():
        for path, (points, why) in per_file.items():
            score[path] += points * idf[g]
            matched[path] += 1
            reasons.setdefault(path, set()).update(why)
    for path in score:  # files that match more of the question's words rank higher
        score[path] *= matched[path]
    root = Path(project["root_path"])
    by_path = {f["path"]: f for f in project["files"]}
    candidates = [p for p, _ in score.most_common(30)]
    if not candidates:  # nothing matched the index: fall back to the README and entry points
        candidates = [f["path"] for f in project["files"] if f["path"].lower() == "readme.md"] + [e["path"] for e in a["entrypoints"][:3]]
    snippets = []
    for path in candidates:
        text = read_safe_text(root, path, limit=1_000_000)
        if not text:
            continue
        lines = text.splitlines()
        weight = [sum(idf[g] for g, vs in groups.items() if any(v in line for v in vs)) for line in (x.lower() for x in lines)]
        line_hits = [i for i, w in enumerate(weight) if w]
        best = max(line_hits, key=lambda i: sum(weight[j] for j in line_hits if abs(j - i) <= WINDOW)) if line_hits else 0
        start, end = max(0, best - WINDOW), min(len(lines), best + WINDOW + 1)
        body = "\n".join(lines[start:end])[:SNIPPET_CHARS]
        snippets.append(
            {
                "path": path,
                "start": start + 1,
                "end": end,
                "score": score[path] + 0.5 * sum(min(w, 6) for w in weight),
                "symbol": enclosing_symbol(by_path.get(path, {}).get("symbols", []), best + 1),
                "why": sorted(reasons.get(path, {"fallback context"}))[:4],
                "text": body,
            }
        )
    snippets.sort(key=lambda s: -s["score"])
    return snippets[:MAX_SNIPPETS]


def facts_summary(project: dict) -> str:
    a = project["analysis"]
    return "\n".join(
        [
            f"Project: {project['name']} ({'; '.join(project['project_types'])})",
            "Languages: " + ", ".join(f"{lang['name']} {lang['percent']}%" for lang in project["languages"][:5]),
            "Frameworks: " + ", ".join(f["name"] for f in project["frameworks"]),
            "Modules: " + ", ".join(f"{m['path']} ({m['kind']})" for m in a["modules"]),
            f"Endpoints: {len(a['endpoints'])}; data stores: {', '.join(d['tech'] for d in a['databases']) or 'none detected'}",
        ]
    )


def answer(project: dict, question: str, history: list[dict], provider) -> dict:
    snippets = retrieve(project, question)
    sources = [{k: s[k] for k in ("path", "start", "end", "symbol", "why")} for s in snippets]
    if provider.is_mock:
        lines = ["**Mock mode — AI chat is not configured.** Deterministic search over the index found these places:", ""]
        lines += [
            f"- `{s['path']}:{s['start']}-{s['end']}`" + (f" in `{s['symbol']}`" if s["symbol"] else "") + f" — {', '.join(s['why'])}"
            for s in snippets
        ] or ["- No matching files, symbols or routes. Try other words (names of files, functions or routes)."]
        lines += ["", "Set FABLE_API_KEY (or enter a session key in Settings → AI Provider) for answers written by Claude Fable."]
        return {
            "answer": "\n".join(lines),
            "sources": sources,
            "provider": provider.name,
            "model": provider.model,
            "sent_to_provider": False,
            "context_chars": 0,
        }
    context = "\n\n".join(
        f'<snippet path="{s["path"]}" lines="{s["start"]}-{s["end"]}"'
        + (f' symbol="{s["symbol"]}"' if s["symbol"] else "")
        + f">\n{s['text']}\n</snippet>"
        for s in snippets
    )
    messages = [{"role": m["role"], "content": str(m["content"])[:4000]} for m in history[-8:] if m.get("role") in ("user", "assistant")]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    snippets_block = context or "(no matching snippets)"
    content = f"<facts>\n{facts_summary(project)}\n</facts>\n\n<snippets>\n{snippets_block}\n</snippets>\n\nQuestion: {question}"
    messages.append({"role": "user", "content": content})
    gen = provider.generate(CHAT_SYSTEM, messages, max_tokens=16000, effort="medium")
    return {
        "answer": gen.text,
        "sources": sources,
        "provider": provider.name,
        "model": gen.model,
        "sent_to_provider": True,
        "context_chars": len(content),
    }


__all__ = ["answer", "retrieve", "ProviderError"]

"""Symbol extraction: Python via the ast module; other languages via documented regex fallbacks."""

from __future__ import annotations

import ast
import re

MAX_SYMBOLS = 300
AUTH_WORDS = re.compile(r"auth|jwt|token|login|permission|protect|guard|secur|current_user|require_user|ensure", re.I)
HTTP_DECORATORS = {"get", "post", "put", "delete", "patch", "route", "api_route"}

REGEX_SYMBOLS = {  # language -> [(pattern, kind)]; group 1 is the name
    "JavaScript": [
        (r"^\s*(?:export\s+)?(?:default\s+)?class\s+(\w+)", "class"),
        (r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)", "function"),
        (r"^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*(?::\s*[\w<>\[\]]+\s*)?=>", "function"),
        (r"^\s*(?:export\s+)?(?:interface|type)\s+(\w+)\b", "type"),
        (
            r"^\s+(?:public\s+|private\s+|protected\s+|static\s+|async\s+)*"
            r"(?!if\b|for\b|while\b|switch\b|catch\b|return\b)(\w+)\s*\([^)]*\)\s*(?::\s*[\w<>\[\]|, ]+)?\s*\{",
            "method",
        ),
    ],
    "C#": [
        (
            r"^\s*(?:\[[^\]]*\]\s*)*(?:(?:public|private|protected|internal|static|sealed|abstract|partial)\s+)*(?:class|interface|record|struct|enum)\s+(\w+)",
            "class",
        ),
        (r"^\s*(?:(?:public|private|protected|internal|static|async|virtual|override|abstract)\s+)+[\w<>\[\],?. ]+\s+(\w+)\s*\(", "method"),
    ],
    "Java": [
        (r"^\s*(?:(?:public|private|protected|static|final|abstract)\s+)*(?:class|interface|enum|record)\s+(\w+)", "class"),
        (r"^\s*(?:(?:public|private|protected|static|final|synchronized|abstract)\s+)+[\w<>\[\],?. ]+\s+(\w+)\s*\(", "method"),
    ],
    "Kotlin": [
        (r"^\s*(?:\w+\s+)*(?:class|interface|object)\s+(\w+)", "class"),
        (r"^\s*(?:\w+\s+)*fun\s+(?:<[^>]+>\s*)?(\w+)\s*\(", "function"),
    ],
    "Go": [(r"^type\s+(\w+)\s+(?:struct|interface)\b", "class"), (r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*[\[(]", "function")],
    "Rust": [
        (r"^\s*(?:pub\s+)?(?:struct|enum|trait)\s+(\w+)", "class"),
        (r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)", "function"),
    ],
    "Ruby": [(r"^\s*(?:class|module)\s+([\w:]+)", "class"), (r"^\s*def\s+(?:self\.)?(\w+[?!]?)", "method")],
    "PHP": [
        (r"^\s*(?:abstract\s+|final\s+)?(?:class|interface|trait)\s+(\w+)", "class"),
        (r"^\s*(?:(?:public|private|protected|static)\s+)*function\s+(\w+)", "function"),
    ],
}
REGEX_SYMBOLS["TypeScript"] = REGEX_SYMBOLS["JavaScript"]
NOT_NAMES = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "new",
    "else",
    "using",
    "lock",
    "foreach",
    "constructor",
    "super",
    "function",
}


def extract(lang: str | None, text: str) -> dict:
    """{"symbols": [...], "method": "python-ast"|"regex"|None, plus "py" data for Python call resolution}."""
    if lang == "Python":
        info = python_info(text)
        if info is not None:
            return info
    patterns = REGEX_SYMBOLS.get(lang or "")
    if not patterns:
        return {"symbols": [], "method": None}
    symbols, seen = [], set()
    for pattern, kind in patterns:
        for m in re.finditer(pattern, text, re.M):
            name = m.group(1)
            line = text.count("\n", 0, m.start()) + 1
            if name in NOT_NAMES or (name, line) in seen:
                continue
            seen.add((name, line))
            symbols.append({"name": name, "kind": kind, "line": line})
    symbols.sort(key=lambda s: s["line"])
    return {"symbols": symbols[:MAX_SYMBOLS], "method": "regex"}


def python_info(text: str) -> dict | None:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None  # malformed source: caller falls back to "no symbols"
    symbols: list[dict] = []
    calls: list[dict] = []
    imports: dict[str, list] = {}  # local name -> [module spec, imported attribute or None]
    routes: dict[int, dict] = {}  # decorator line -> handler details

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                imports[a.asname or a.name.split(".")[0]] = [a.name if a.asname else a.name.split(".")[0], None]
        elif isinstance(node, ast.ImportFrom):
            mod = "." * node.level + (node.module or "")
            for a in node.names:
                if a.name != "*":
                    imports[a.asname or a.name] = [mod, a.name]

    def visit(node, owner: str | None):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                symbols.append(
                    {
                        "name": child.name,
                        "kind": "class",
                        "line": child.lineno,
                        "end_line": child.end_lineno,
                        "bases": [ast.unparse(b) for b in child.bases][:5],
                    }
                )
                visit(child, child.name)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{owner}.{child.name}" if owner else child.name
                symbols.append(
                    {"name": qual, "kind": "method" if owner else "function", "line": child.lineno, "end_line": child.end_lineno}
                )
                for sub in ast.walk(child):
                    if isinstance(sub, ast.Call):
                        f = sub.func
                        if isinstance(f, ast.Name):
                            calls.append({"caller": qual, "name": f.id, "line": sub.lineno})
                        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id not in ("self", "cls"):
                            calls.append({"caller": qual, "name": f"{f.value.id}.{f.attr}", "line": sub.lineno})
                for dec in child.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr in HTTP_DECORATORS:
                        routes[dec.lineno] = route_details(child, dec, qual)
                visit(child, qual if not owner else owner)

    visit(tree, None)
    symbols.sort(key=lambda s: s["line"])
    return {"symbols": symbols[:MAX_SYMBOLS], "method": "python-ast", "py": {"imports": imports, "calls": calls[:2000], "routes": routes}}


def route_details(fn, dec: ast.Call, qual: str) -> dict:
    kw = {k.arg: ast.unparse(k.value) for k in dec.keywords if k.arg}
    params, auth = [], []
    defaults = [None] * (len(fn.args.args) - len(fn.args.defaults)) + list(fn.args.defaults)
    for arg, default in zip(fn.args.args, defaults, strict=True):
        if arg.annotation is not None:
            params.append(f"{arg.arg}: {ast.unparse(arg.annotation)}")
        dep = ast.unparse(default) if default is not None else ""
        if "Depends(" in dep or "Security(" in dep:
            if AUTH_WORDS.search(dep) or AUTH_WORDS.search(arg.arg):
                auth.append(dep)
    for k in ("dependencies",):
        if k in kw and AUTH_WORDS.search(kw[k]):
            auth.append(kw[k])
    out = {"handler": qual, "handler_method": "python-ast"}
    if params:
        out["request"] = ", ".join(params)
    if "response_model" in kw:
        out["response"] = kw["response_model"]
    if auth:
        out["auth"] = "; ".join(auth)
    return out


def regex_handler(lang: str, text: str, match_end: int, call_style: bool) -> dict:
    """Handler and auth hints for a route found by regex (labelled as regex-derived)."""
    out: dict = {}
    if call_style:  # app.get('/x', auth, ctrl.list)  /  HandleFunc("/x", h.List)  /  MapGet("/x", Handler)
        args, depth = [], 0
        for ch in text[match_end : match_end + 600]:  # read up to the parenthesis that closes the route call
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            args.append(ch)
        args = "".join(args)
        parts = [p.strip() for p in re.split(r",(?![^(]*\))", args) if p.strip()]
        if parts:
            last = parts[-1]
            middleware = [p for p in parts[:-1] if re.fullmatch(r"[\w.$()]+", p)]
            wrapped = re.fullmatch(r"([\w.$]+)\(\s*([\w.$]+)\s*\)", last)  # e.g. s.withAuth(s.handleX)
            if wrapped:
                last = wrapped.group(2)
                middleware.append(wrapped.group(1))
            out["handler"] = last if re.fullmatch(r"[\w.$]+", last) else "inline handler"
            if any(AUTH_WORDS.search(m) for m in middleware):
                out["auth"] = ", ".join(m for m in middleware if AUTH_WORDS.search(m))
    else:  # attribute/decorator style: the next method signature names the handler
        after = text[match_end : match_end + 600]
        m = re.search(r"(?:public|private|protected|async|func|def|fun)\s+[\w<>\[\],?. ]*?(\w+)\s*\(", after) or re.search(
            r"^\s*(?:async\s+)?(\w+)\s*\(", after, re.M
        )
        if m and m.group(1) not in NOT_NAMES:
            out["handler"] = m.group(1)
        before = text[max(0, match_end - 400) : match_end]
        if re.search(r"\[Authorize|@PreAuthorize|@Secured|@RolesAllowed|@UseGuards\(", before + after[:200]):
            out["auth"] = "authorization attribute/decorator"
    if out:
        out["handler_method"] = "regex"
    return out


def enclosing_symbol(symbols: list[dict], line: int) -> str | None:
    best = None
    for s in symbols:
        if s["line"] <= line and (s.get("end_line") or s["line"]) >= line:
            best = s["name"]
        elif s["line"] <= line and "end_line" not in s:
            best = s["name"]
    return best

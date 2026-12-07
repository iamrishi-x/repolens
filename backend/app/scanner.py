"""Repository scanner: walks a local directory and extracts facts. No AI involved."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import tomllib
from collections import Counter
from pathlib import Path

from . import analyzer
from . import symbols as symbolmod
from .config import SCHEMA_VERSION
from .security import is_inside, is_link, is_sensitive, scrub_url

IGNORED_DIRS = {
    "node_modules",
    "bin",
    "obj",
    ".git",
    "dist",
    "build",
    "venv",
    ".venv",
    "virtualenv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".next",
    ".nuxt",
    ".svelte-kit",
    ".turbo",
    ".parcel-cache",
    "coverage",
    ".gradle",
    ".idea",
    ".vs",
    "target",
    "vendor",
    "bower_components",
    ".terraform",
}
MAX_DEPTH = 25

LANGUAGES = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".cs": "C#",
    ".java": "Java",
    ".kt": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cc": "C++",
    ".scala": "Scala",
    ".dart": "Dart",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".less": "LESS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".razor": "Razor",
    ".cshtml": "Razor",
    ".md": "Markdown",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
}
NON_CODE = {"Markdown", "JSON", "YAML", "TOML", "XML"}

CONFIG_FILES = [  # (glob on file name, or on path when it contains "/", description). First match wins.
    ("package.json", "Node.js manifest: dependencies and npm scripts"),
    ("tsconfig*.json", "TypeScript compiler options"),
    ("vite.config.*", "Vite dev server and build configuration"),
    ("next.config.*", "Next.js configuration"),
    ("webpack.config.*", "Webpack bundler configuration"),
    ("angular.json", "Angular workspace configuration"),
    ("tailwind.config.*", "Tailwind CSS configuration"),
    ("postcss.config.*", "PostCSS configuration"),
    ("eslint.config.*", "ESLint rules"),
    (".eslintrc*", "ESLint rules"),
    (".prettierrc*", "Prettier formatting rules"),
    ("jest.config.*", "Jest test configuration"),
    ("vitest.config.*", "Vitest test configuration"),
    ("requirements*.txt", "Python dependencies (pip)"),
    ("pyproject.toml", "Python project metadata, dependencies and tool settings"),
    ("setup.py", "Python package setup script"),
    ("setup.cfg", "Python package configuration"),
    ("pipfile", "Python dependencies (Pipenv)"),
    ("pytest.ini", "pytest configuration"),
    ("tox.ini", "tox test environments"),
    ("alembic.ini", "Alembic database migration configuration"),
    ("*.sln", ".NET solution"),
    ("*.csproj", ".NET project: target framework and NuGet packages"),
    ("appsettings*.json", "ASP.NET Core application settings"),
    ("launchsettings.json", ".NET launch profiles (URLs, environment)"),
    ("web.config", "IIS / ASP.NET configuration"),
    ("global.json", ".NET SDK version pin"),
    ("nuget.config", "NuGet package sources"),
    ("pom.xml", "Maven build and dependencies"),
    ("build.gradle*", "Gradle build script"),
    ("settings.gradle*", "Gradle settings"),
    ("application*.properties", "Spring application properties"),
    ("application*.yml", "Spring application configuration"),
    ("go.mod", "Go module definition and dependencies"),
    ("cargo.toml", "Rust crate manifest"),
    ("gemfile", "Ruby dependencies (Bundler)"),
    ("composer.json", "PHP dependencies (Composer)"),
    ("dockerfile*", "Docker image build instructions"),
    ("docker-compose*.y*ml", "Docker Compose multi-container setup"),
    ("compose.y*ml", "Docker Compose multi-container setup"),
    ("makefile", "Make build/automation targets"),
    ("justfile", "just task runner recipes"),
    ("procfile", "Process definitions (Heroku-style)"),
    (".env.example", "Example environment variables"),
    (".env.sample", "Example environment variables"),
    (".env.template", "Example environment variables"),
    (".env*", "Local environment variables (contents never read by RepoLens)"),
    (".gitignore", "Files excluded from git"),
    (".editorconfig", "Editor formatting conventions"),
    (".github/workflows/*", "GitHub Actions CI/CD workflow"),
    (".gitlab-ci.yml", "GitLab CI pipeline"),
    ("azure-pipelines.yml", "Azure DevOps pipeline"),
    ("jenkinsfile", "Jenkins pipeline"),
    ("vercel.json", "Vercel deployment configuration"),
    ("netlify.toml", "Netlify deployment configuration"),
    ("serverless.yml", "Serverless Framework configuration"),
    (".goreleaser.y*ml", "GoReleaser configuration"),
]

# dependency name -> (display name, category); matched against manifest dependencies
FRAMEWORKS = {
    "node": {
        "react": ("React", "frontend"),
        "next": ("Next.js", "frontend"),
        "vue": ("Vue", "frontend"),
        "nuxt": ("Nuxt", "frontend"),
        "@angular/core": ("Angular", "frontend"),
        "svelte": ("Svelte", "frontend"),
        "@sveltejs/kit": ("SvelteKit", "frontend"),
        "solid-js": ("SolidJS", "frontend"),
        "preact": ("Preact", "frontend"),
        "react-router-dom": ("React Router", "frontend"),
        "react-router": ("React Router", "frontend"),
        "@tanstack/react-query": ("TanStack Query", "frontend"),
        "@reduxjs/toolkit": ("Redux Toolkit", "frontend"),
        "tailwindcss": ("Tailwind CSS", "frontend"),
        "express": ("Express", "backend"),
        "@nestjs/core": ("NestJS", "backend"),
        "fastify": ("Fastify", "backend"),
        "koa": ("Koa", "backend"),
        "hono": ("Hono", "backend"),
        "graphql": ("GraphQL", "backend"),
        "socket.io": ("Socket.IO", "backend"),
        "electron": ("Electron", "desktop"),
        "react-native": ("React Native", "mobile"),
        "vite": ("Vite", "build"),
        "webpack": ("Webpack", "build"),
        "typescript": ("TypeScript", "build"),
        "jest": ("Jest", "testing"),
        "vitest": ("Vitest", "testing"),
        "@playwright/test": ("Playwright", "testing"),
        "cypress": ("Cypress", "testing"),
        "prisma": ("Prisma", "database"),
        "@prisma/client": ("Prisma", "database"),
        "mongoose": ("Mongoose", "database"),
        "typeorm": ("TypeORM", "database"),
        "sequelize": ("Sequelize", "database"),
        "pg": ("node-postgres", "database"),
    },
    "python": {
        "fastapi": ("FastAPI", "backend"),
        "flask": ("Flask", "backend"),
        "django": ("Django", "backend"),
        "starlette": ("Starlette", "backend"),
        "uvicorn": ("Uvicorn", "backend"),
        "celery": ("Celery", "backend"),
        "sqlalchemy": ("SQLAlchemy", "database"),
        "alembic": ("Alembic", "database"),
        "pymongo": ("PyMongo", "database"),
        "psycopg2": ("psycopg2", "database"),
        "psycopg": ("psycopg", "database"),
        "redis": ("Redis client", "database"),
        "pydantic": ("Pydantic", "other"),
        "pytest": ("pytest", "testing"),
        "streamlit": ("Streamlit", "frontend"),
        "textual": ("Textual", "cli"),
        "click": ("Click", "cli"),
        "typer": ("Typer", "cli"),
        "rich": ("Rich", "cli"),
        "anthropic": ("Anthropic SDK", "ai"),
        "openai": ("OpenAI SDK", "ai"),
        "langchain": ("LangChain", "ai"),
        "pandas": ("pandas", "data"),
        "numpy": ("NumPy", "data"),
        "torch": ("PyTorch", "ml"),
        "requests": ("Requests", "other"),
        "httpx": ("HTTPX", "other"),
        "boto3": ("AWS SDK (boto3)", "cloud"),
    },
    "go": {
        "github.com/gin-gonic/gin": ("Gin", "backend"),
        "github.com/labstack/echo": ("Echo", "backend"),
        "github.com/go-chi/chi": ("Chi", "backend"),
        "github.com/gofiber/fiber": ("Fiber", "backend"),
        "github.com/gorilla/mux": ("Gorilla Mux", "backend"),
        "google.golang.org/grpc": ("gRPC", "backend"),
        "github.com/spf13/cobra": ("Cobra", "cli"),
        "github.com/urfave/cli": ("urfave/cli", "cli"),
        "github.com/charmbracelet/bubbletea": ("Bubble Tea", "cli"),
        "gorm.io/gorm": ("GORM", "database"),
        "github.com/jackc/pgx": ("pgx (PostgreSQL)", "database"),
        "github.com/mattn/go-sqlite3": ("go-sqlite3", "database"),
    },
    "dotnet": {
        "microsoft.entityframeworkcore": ("Entity Framework Core", "database"),
        "dapper": ("Dapper", "database"),
        "swashbuckle.aspnetcore": ("Swagger (Swashbuckle)", "backend"),
        "mediatr": ("MediatR", "backend"),
        "xunit": ("xUnit", "testing"),
        "nunit": ("NUnit", "testing"),
        "mstest.testframework": ("MSTest", "testing"),
    },
    "java": {
        "spring-boot-starter-web": ("Spring Boot (Web)", "backend"),
        "spring-boot-starter-data-jpa": ("Spring Data JPA", "database"),
        "spring-boot-starter": ("Spring Boot", "backend"),
        "quarkus": ("Quarkus", "backend"),
        "micronaut": ("Micronaut", "backend"),
        "hibernate-core": ("Hibernate", "database"),
        "junit": ("JUnit", "testing"),
    },
    "rust": {
        "actix-web": ("Actix Web", "backend"),
        "axum": ("Axum", "backend"),
        "rocket": ("Rocket", "backend"),
        "tokio": ("Tokio", "other"),
        "clap": ("clap", "cli"),
        "diesel": ("Diesel", "database"),
        "sqlx": ("SQLx", "database"),
        "tauri": ("Tauri", "desktop"),
    },
    "ruby": {"rails": ("Ruby on Rails", "backend"), "sinatra": ("Sinatra", "backend")},
    "php": {"laravel/framework": ("Laravel", "backend"), "symfony/framework-bundle": ("Symfony", "backend")},
}

# ---- per-file patterns -------------------------------------------------------------------------

ROUTE_PATTERNS = {  # language -> [(regex with groups (method, path) or (path,), description)]
    "Python": [
        (r"@\w+\.(get|post|put|delete|patch)\(\s*[\"']([^\"']*)[\"']", "route decorator"),
        (r"@\w+\.route\(\s*[\"']([^\"']*)[\"']", "Flask route decorator"),
        (r"\b(?:re_)?path\(\s*r?[\"']([^\"']*)[\"']\s*,", "Django URL pattern"),
    ],
    "JavaScript": [
        (r"\b(?:app|router|server|routes)\.(get|post|put|delete|patch|all)\(\s*[\"'`]([^\"'`]*)[\"'`]", "Express-style route"),
        (r"@(Get|Post|Put|Delete|Patch)\(\s*(?:[\"'`]([^\"'`]*)[\"'`])?\s*\)", "NestJS route decorator"),
    ],
    "C#": [
        (r"\[Http(Get|Post|Put|Delete|Patch)(?:\(\s*\"([^\"]*)\"\s*\))?\]", "ASP.NET action attribute"),
        (r"\.Map(Get|Post|Put|Delete|Patch)\(\s*\"([^\"]*)\"", "ASP.NET minimal API"),
    ],
    "Java": [(r"@(Get|Post|Put|Delete|Patch|Request)Mapping\(\s*(?:value\s*=\s*|path\s*=\s*)?\"([^\"]*)\"", "Spring mapping")],
    "Go": [
        (r"\.(GET|POST|PUT|DELETE|PATCH|Get|Post|Put|Delete|Patch)\(\s*\"(/[^\"]*)\"", "router method"),
        (r"\bHandle(?:Func)?\(\s*\"([^\"]*)\"", "net/http handler"),
    ],
}
ROUTE_PATTERNS["TypeScript"] = ROUTE_PATTERNS["JavaScript"]
ROUTE_PATTERNS["Kotlin"] = ROUTE_PATTERNS["Java"]

PREFIX_PATTERNS = {  # class/router-level prefixes, prepended to routes found in the same file
    "Python": r"APIRouter\([^)]*prefix\s*=\s*[\"']([^\"']*)[\"']",
    "JavaScript": r"@Controller\(\s*[\"'`]([^\"'`]*)[\"'`]",
    "C#": r"\[Route\(\s*\"([^\"]*)\"\s*\)\]",
    "Java": r"@RequestMapping\(\s*(?:value\s*=\s*|path\s*=\s*)?\"([^\"]*)\"\s*\)\s*(?:public\s+)?(?:@\w+\s+)*class",
}
PREFIX_PATTERNS["TypeScript"] = PREFIX_PATTERNS["JavaScript"]
PREFIX_PATTERNS["Kotlin"] = PREFIX_PATTERNS["Java"]

CONTROLLER_MARKERS = [  # content evidence that a file defines HTTP handlers, even without a literal path
    (r"\bAPIRouter\(|\bFastAPI\(|\bFlask\(__name__\)|\bBlueprint\(", "creates a web app/router"),
    (r"\[ApiController\]|:\s*ControllerBase\b|:\s*Controller\b", "ASP.NET controller class"),
    (r"@RestController|@Controller\b", "Spring/Nest controller annotation"),
    (r"\bhttp\.ResponseWriter\b", "net/http handler signature"),
    (r"\bexpress\.Router\(\)|\bexpress\(\)", "creates an Express app/router"),
]
SERVICE_MARKERS = [(r"@Service\b|@Injectable\(", "service annotation")]
REPOSITORY_MARKERS = [(r"@Repository\b|extends\s+(?:Jpa|Crud)Repository|\bRepository<|getRepository\(", "repository pattern")]
MODEL_MARKERS = [
    (r"class\s+\w+\((?:\w+\.)?BaseModel\)", "Pydantic model"),
    (r"class\s+\w+\((?:\w+\.)?Model\)", "ORM model class"),
    (r"@Entity\b|\[Table\(", "ORM entity annotation"),
    (r"new\s+(?:mongoose\.)?Schema\(", "Mongoose schema"),
    (r"declarative_base\(|DeclarativeBase\b|Mapped\[", "SQLAlchemy model"),
]
DB_IMPORTS = [  # matched against import lines only, to avoid false hits in comments/strings
    (r"\bsqlalchemy\b", "SQLAlchemy"),
    (r"\bpsycopg2?\b|\basyncpg\b", "PostgreSQL"),
    (r"\bpymongo\b|\bmotor\b", "MongoDB"),
    (r"\bsqlite3\b|better-sqlite3|go-sqlite3|modernc\.org/sqlite", "SQLite"),
    (r"\bredis\b", "Redis"),
    (r"\bmongoose\b|go\.mongodb\.org", "MongoDB"),
    (r"@prisma/client", "Prisma"),
    (r"\btypeorm\b", "TypeORM"),
    (r"\bsequelize\b", "Sequelize"),
    (r"[\"']pg[\"']|jackc/pgx|lib/pq", "PostgreSQL"),
    (r"[\"']mysql2?[\"']|go-sql-driver/mysql|\bpymysql\b", "MySQL"),
    (r"\bknex\b", "Knex"),
    (r"Microsoft\.EntityFrameworkCore", "Entity Framework Core"),
    (r"System\.Data\.SqlClient|Microsoft\.Data\.SqlClient", "SQL Server"),
    (r"\bDapper\b", "Dapper"),
    (r"gorm\.io/gorm", "GORM"),
    (r"\"database/sql\"", "database/sql"),
    (r"javax\.persistence|jakarta\.persistence|springframework\.data", "JPA"),
    (r"\bjava\.sql\b", "JDBC"),
    (r"django\.db", "Django ORM"),
]
IMPORT_LINE = re.compile(r"^\s*(?:import\s|from\s+\S+\s+import\s|using\s+[\w.]+\s*;|#include|.*\brequire\(|.*\bfrom\s+[\"'])", re.M)
HTTP_CLIENT = re.compile(
    r"""\b(?:fetch|axios(?:\.\w+)?|\$http\.\w+|ky(?:\.\w+)?|request)\(\s*[`'"]([^`'"]+)[`'"]|[`'"](/api(?:/[^`'"\s]*)?)[`'"]"""
)
UI_EXT = {".vue", ".svelte", ".razor", ".cshtml"}
JSX = re.compile(r"<[A-Z][\w.]*[\s/>]|<(?:div|span|main|section|button|form|ul|header|nav)\b|<>")
TEST_NAME = re.compile(r"(^test_.*\.py$|_test\.(py|go)$|\.(test|spec)\.[jt]sx?$|Tests?\.cs$|Test\.java$)")
TEST_DIRS = {"test", "tests", "__tests__", "spec", "e2e"}
CALL_STYLE_ROUTES = {"Express-style route", "router method", "net/http handler", "ASP.NET minimal API"}


def config_description(rel: str) -> str | None:
    name = rel.rsplit("/", 1)[-1].lower()
    for pattern, desc in CONFIG_FILES:
        target = rel.lower() if "/" in pattern else name
        if fnmatch.fnmatch(target, pattern.lower()) or ("/" in pattern and fnmatch.fnmatch(target, "*/" + pattern.lower())):
            return desc
    return None


def read_text(path: Path) -> tuple[str | None, str | None]:
    """(text, skip reason)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None, "unreadable"
    if b"\0" in data[:8192]:
        return None, "binary"
    return data.decode("utf-8", errors="replace"), None


def detect_file(rel: str, lang: str | None, text: str) -> dict:
    """Roles, endpoints, imports, DB hits and HTTP-client calls for one source file."""
    name = rel.rsplit("/", 1)[-1]
    parts = [p.lower() for p in rel.split("/")[:-1]]
    ext = os.path.splitext(name)[1].lower()
    out = {"roles": [], "endpoints": [], "imports": [], "db": [], "http_calls": []}
    roles = out["roles"]

    def add(role, confidence, evidence):
        if not any(r["role"] == role for r in roles):
            roles.append({"role": role, "confidence": confidence, "evidence": evidence})

    out["imports"] = extract_imports(lang, text)
    if TEST_NAME.search(name) or TEST_DIRS & set(parts):
        add("test", "confirmed", "test naming convention")
        return out  # tests are not analysed further to avoid noise

    # entry points
    if lang == "Python" and re.search(r"if\s+__name__\s*==\s*[\"']__main__[\"']", text):
        add("entrypoint", "confirmed", "has if __name__ == '__main__'")
    elif lang == "Go" and re.search(r"^package main\b", text, re.M) and "func main()" in text:
        add("entrypoint", "confirmed", "package main with func main()")
    elif re.search(
        r"static\s+(?:async\s+)?\w*\s*void\s+Main\(|WebApplication\.CreateBuilder|@SpringBootApplication|public static void main\(", text
    ):
        add("entrypoint", "confirmed", "program entry point")
    elif lang in ("TypeScript", "JavaScript") and re.search(r"\bcreateRoot\(|ReactDOM\.render\(|createApp\(|\.listen\(\s*\w*", text):
        add("entrypoint", "confirmed", "mounts the UI or starts a server")
    elif name in ("main.py", "app.py", "manage.py", "wsgi.py", "asgi.py", "__main__.py", "Program.cs", "main.rs", "server.js", "index.js"):
        add("entrypoint", "inferred", f"conventional entry file name '{name}'")

    # API routes
    prefix = ""
    if lang in PREFIX_PATTERNS and (m := re.search(PREFIX_PATTERNS[lang], text)):
        prefix = m.group(1)
        if "[controller]" in prefix.lower() and (c := re.search(r"class\s+(\w+?)Controller\b", text)):
            prefix = re.sub(r"\[controller\]", c.group(1).lower(), prefix, flags=re.I)
    for pattern, desc in ROUTE_PATTERNS.get(lang or "", []):
        for m in re.finditer(pattern, text):
            if m.lastindex == 1:
                method, path = "ANY", m.group(1)
                if " " in path.strip():  # Go 1.22 "GET /path" patterns
                    method, path = path.strip().split(" ", 1)
            else:
                method, path = m.group(1).upper(), m.group(2) or ""
            if desc == "Django URL pattern":
                path = "/" + path.lstrip("^")
            if method == "REQUEST":
                method = "ANY"
            full = "/" + "/".join(s.strip("/") for s in (prefix, path) if s.strip("/"))
            ep = {"method": method, "path": full, "line": text.count("\n", 0, m.start()) + 1, "evidence": desc}
            if lang != "Python":
                ep.update(symbolmod.regex_handler(lang, text, m.end(), desc in CALL_STYLE_ROUTES))
            out["endpoints"].append(ep)
    if out["endpoints"]:
        add("controller", "confirmed", f"{len(out['endpoints'])} route definition(s)")
    else:
        for pattern, desc in CONTROLLER_MARKERS:
            if re.search(pattern, text):
                add("controller", "confirmed", desc)
                break

    # services / repositories / models: annotations are confirmed, naming conventions are inferred
    lowered = name.lower()
    for role, markers, words in (
        ("service", SERVICE_MARKERS, ("service",)),
        ("repository", REPOSITORY_MARKERS, ("repository", "repositories", "repo", "dao")),
        ("model", MODEL_MARKERS, ("model", "models", "entity", "entities", "schema", "schemas", "dto")),
    ):
        hit = next((desc for p, desc in markers if re.search(p, text)), None)
        if hit:
            add(role, "confirmed", hit)
        elif any(w in re.split(r"[^a-z]", lowered) or w in parts for w in words) or any(
            lowered.startswith(w) or re.search(w + r"\.\w+$", lowered) for w in words if len(w) > 4
        ):
            add(role, "inferred", f"file or folder named like a {role}")

    # database integrations (from import lines)
    import_text = "\n".join(m.group(0) for m in re.finditer(r"^.*$", text, re.M) if IMPORT_LINE.match(m.group(0)))
    if lang == "Go":
        import_text += "\n" + "\n".join(f'"{i}"' for i in out["imports"])
    for pattern, tech in DB_IMPORTS:
        if (m := re.search(pattern, import_text)) and tech not in out["db"]:
            out["db"].append(tech)
    if lang == "C#" and re.search(r":\s*DbContext\b", text) and "Entity Framework Core" not in out["db"]:
        out["db"].append("Entity Framework Core")
    if out["db"]:
        add("database", "confirmed", "imports " + ", ".join(out["db"]))
        out["sql"] = sql_tables(text)

    # frontend
    if ext in UI_EXT or (ext in (".tsx", ".jsx") and JSX.search(text)):
        add("ui-component", "confirmed", "renders UI markup")
    if lang in ("TypeScript", "JavaScript", "Vue", "Svelte"):
        calls = sorted({(m.group(1) or m.group(2)) for m in HTTP_CLIENT.finditer(text)})
        calls = [c for c in calls if c.startswith("/") or c.startswith("http")]
        if calls:
            out["http_calls"] = calls = [scrub_url(c) for c in calls[:20]]
            add("api-client", "confirmed", "calls HTTP endpoints: " + ", ".join(calls[:3]))
    return out


SQL_STRING = re.compile(r"""(["'`])((?:(?!\1).){0,2000}?)\1""", re.S)
SQL_TABLE = re.compile(
    r"\b(?:(select)\b.*?\bfrom|(insert)\s+into|(update)|(delete)\s+from|(merge)\s+into)\s+[\[\"`]?([A-Za-z_][\w$]*(?:\.[A-Za-z_][\w$]*)?)",
    re.I | re.S,
)


def sql_tables(text: str) -> list[dict]:
    """Tables named in SQL string literals of data-access files: [{table, op: read|write, line}] (inferred evidence)."""
    found: dict[tuple, dict] = {}
    for lit in SQL_STRING.finditer(text):
        body = lit.group(2)
        if not re.match(r"\s*(select|insert|update|delete|merge|with)\b", body, re.I):
            continue
        line = text.count("\n", 0, lit.start()) + 1
        for m in SQL_TABLE.finditer(body):
            op = "read" if m.group(1) else "write"
            table = m.group(6).lower()
            if table not in ("set", "values", "select", "dual"):
                found.setdefault((table, op), {"table": table, "op": op, "line": line})
    return list(found.values())[:50]


def extract_imports(lang: str | None, text: str) -> list[str]:
    specs: list[str] = []
    if lang == "Python":
        # names run to the end of the line, or across lines only inside parentheses
        for m in re.finditer(r"^[ \t]*from[ \t]+(\.+[\w.]*|[\w.]+)[ \t]+import[ \t]+(\([^)]*\)|[^\n#]+)", text, re.M):
            mod = m.group(1)
            names = [n.split()[0] for n in m.group(2).strip("()").replace("\\", " ").split(",") if n.split()]
            specs.append(mod)
            specs.extend(f"{mod}{'' if mod.endswith('.') else '.'}{n}" for n in names if n and n != "*")
        for m in re.finditer(r"^\s*import\s+([\w.]+(?:\s*,\s*[\w.]+)*)", text, re.M):
            specs.extend(s.strip() for s in m.group(1).split(","))
    elif lang in ("TypeScript", "JavaScript", "Vue", "Svelte"):
        for m in re.finditer(
            r"""(?:\bimport|\bexport)\s+(?:[^'";]*?\sfrom\s+)?['"]([^'"]+)['"]|\brequire\(\s*['"]([^'"]+)['"]\s*\)|\bimport\(\s*['"]([^'"]+)['"]\s*\)""",
            text,
        ):
            specs.append(m.group(1) or m.group(2) or m.group(3))
    elif lang == "Go":
        for m in re.finditer(r"^import\s+(?:\w+\s+)?\"([^\"]+)\"|^import\s*\(([^)]*)\)", text, re.M):
            if m.group(1):
                specs.append(m.group(1))
            else:
                specs.extend(re.findall(r"\"([^\"]+)\"", m.group(2)))
    elif lang in ("Java", "Kotlin"):
        specs = re.findall(r"^\s*import\s+(?:static\s+)?([\w.]+)", text, re.M)
    elif lang == "C#":
        specs = ["using:" + s for s in re.findall(r"^\s*using\s+(?:static\s+)?([\w.]+)\s*;", text, re.M)]
        specs += ["namespace:" + s for s in re.findall(r"^\s*namespace\s+([\w.]+)", text, re.M)]
    return specs


# ---- manifests ---------------------------------------------------------------------------------


def parse_manifest(rel: str, text: str) -> dict | None:
    """Returns {ecosystem, name, dependencies, dev_dependencies, scripts, meta} or None."""
    name = rel.rsplit("/", 1)[-1]
    low = name.lower()
    try:
        if low == "package.json":
            data = json.loads(text)
            return {
                "ecosystem": "node",
                "name": data.get("name"),
                "dependencies": sorted(data.get("dependencies") or {}),
                "dev_dependencies": sorted(data.get("devDependencies") or {}),
                "scripts": data.get("scripts") or {},
                "meta": {k: data[k] for k in ("main", "bin", "type", "engines", "workspaces") if k in data},
            }
        if low == "pyproject.toml":
            data = tomllib.loads(text)
            proj = data.get("project", {})
            poetry = data.get("tool", {}).get("poetry", {})
            deps = [req_name(d) for d in proj.get("dependencies", [])] + [d for d in poetry.get("dependencies", {}) if d != "python"]
            dev = [req_name(d) for group in proj.get("optional-dependencies", {}).values() for d in group]
            scripts = proj.get("scripts", {}) or poetry.get("scripts", {})
            return {
                "ecosystem": "python",
                "name": proj.get("name") or poetry.get("name"),
                "dependencies": sorted(set(deps)),
                "dev_dependencies": sorted(set(dev)),
                "scripts": scripts,
                "meta": {"requires-python": proj.get("requires-python")},
            }
        if fnmatch.fnmatch(low, "requirements*.txt"):
            deps = [req_name(line) for line in text.splitlines() if line.strip() and not line.strip().startswith(("#", "-"))]
            return {
                "ecosystem": "python",
                "name": None,
                "dependencies": [] if "dev" in low else sorted(set(deps)),
                "dev_dependencies": sorted(set(deps)) if "dev" in low else [],
                "scripts": {},
                "meta": {},
            }
        if low in ("setup.py", "pipfile"):
            return {"ecosystem": "python", "name": None, "dependencies": [], "dev_dependencies": [], "scripts": {}, "meta": {}}
        if low == "go.mod":
            module = re.search(r"^module\s+(\S+)", text, re.M)
            deps = re.findall(r"^\s*(?:require\s+)?([\w.\-]+\.[\w.\-]+/[\w./\-]+)\s+v[\w.\-+]+", text, re.M)
            go = re.search(r"^go\s+(\S+)", text, re.M)
            return {
                "ecosystem": "go",
                "name": module.group(1) if module else None,
                "dependencies": sorted(set(deps)),
                "dev_dependencies": [],
                "scripts": {},
                "meta": {"go": go.group(1) if go else None},
            }
        if low.endswith(".csproj"):
            sdk = re.search(r"<Project\s+Sdk=\"([^\"]+)\"", text)
            tf = re.search(r"<TargetFrameworks?>([^<]+)<", text)
            deps = re.findall(r"<PackageReference\s+Include=\"([^\"]+)\"", text)
            refs = re.findall(r"<ProjectReference\s+Include=\"([^\"]+)\"", text)
            return {
                "ecosystem": "dotnet",
                "name": name[:-7],
                "dependencies": sorted(deps),
                "dev_dependencies": [],
                "scripts": {},
                "meta": {
                    "sdk": sdk.group(1) if sdk else None,
                    "target_framework": tf.group(1) if tf else None,
                    "project_references": [r.replace("\\", "/") for r in refs],
                },
            }
        if low == "pom.xml" or low.startswith("build.gradle"):
            deps = re.findall(r"<artifactId>([^<]+)</artifactId>", text) + re.findall(r"[\"'][\w.\-]+:([\w.\-]+)(?::[^\"']*)?[\"']", text)
            return {"ecosystem": "java", "name": None, "dependencies": sorted(set(deps)), "dev_dependencies": [], "scripts": {}, "meta": {}}
        if low == "cargo.toml":
            data = tomllib.loads(text)
            return {
                "ecosystem": "rust",
                "name": data.get("package", {}).get("name"),
                "dependencies": sorted(data.get("dependencies", {})),
                "dev_dependencies": sorted(data.get("dev-dependencies", {})),
                "scripts": {},
                "meta": {},
            }
        if low == "gemfile":
            return {
                "ecosystem": "ruby",
                "name": None,
                "dependencies": sorted(set(re.findall(r"^\s*gem\s+['\"]([^'\"]+)", text, re.M))),
                "dev_dependencies": [],
                "scripts": {},
                "meta": {},
            }
        if low == "composer.json":
            data = json.loads(text)
            return {
                "ecosystem": "php",
                "name": data.get("name"),
                "dependencies": sorted(data.get("require") or {}),
                "dev_dependencies": sorted(data.get("require-dev") or {}),
                "scripts": data.get("scripts") or {},
                "meta": {},
            }
    except (ValueError, tomllib.TOMLDecodeError, AttributeError, TypeError):
        return {
            "ecosystem": "unknown",
            "name": None,
            "dependencies": [],
            "dev_dependencies": [],
            "scripts": {},
            "meta": {"error": f"could not parse {name}"},
        }
    return None


def req_name(spec: str) -> str:
    return re.split(r"[\s<>=!~;\[@]", spec.strip(), maxsplit=1)[0].lower()


def frameworks_for(pkg: dict) -> list[dict]:
    table = FRAMEWORKS.get(pkg["ecosystem"], {})
    found = {}
    for dep in pkg["dependencies"] + pkg["dev_dependencies"]:
        key = dep.lower()
        hit = table.get(key) or next(
            (v for k, v in table.items() if pkg["ecosystem"] in ("go", "dotnet", "java") and key.startswith(k)), None
        )
        if hit:
            found[hit[0]] = {"name": hit[0], "category": hit[1], "evidence": f"dependency '{dep}'"}
    sdk = (pkg["meta"].get("sdk") or "") if pkg["ecosystem"] == "dotnet" else ""
    if sdk.endswith(".Web"):
        found["ASP.NET Core"] = {"name": "ASP.NET Core", "category": "backend", "evidence": f"project SDK {sdk}"}
    elif "Blazor" in sdk:
        found["Blazor"] = {"name": "Blazor", "category": "frontend", "evidence": f"project SDK {sdk}"}
    return list(found.values())


# ---- main entry --------------------------------------------------------------------------------


def scan(root_path: str, settings: dict, progress=None) -> dict:
    """Scan a validated root. progress(stage, percent, message) is called as work proceeds."""
    root = Path(root_path).resolve()
    report = progress or (lambda *a: None)
    ignored = IGNORED_DIRS | {d.lower() for d in settings.get("extra_ignored_dirs", [])}
    max_bytes = int(settings.get("max_file_kb", 1024)) * 1024
    max_files = int(settings.get("max_files", 20000))
    skipped: Counter = Counter()
    warnings: list[str] = []

    report("discovering", 2, "Listing files")
    candidates: list[tuple[Path, str]] = []
    dir_count = 0
    for dirpath, dirnames, filenames in os.walk(root):  # followlinks=False: linked folders are never entered
        depth = len(Path(dirpath).relative_to(root).parts)
        keep = []
        for d in sorted(dirnames):
            full = Path(dirpath, d)
            if d.lower() in ignored or (full / "pyvenv.cfg").exists() or (full / "conda-meta").is_dir():
                skipped[d] += 1
            elif is_link(full):
                skipped["(linked folders)"] += 1
            elif depth >= MAX_DEPTH:
                skipped["(depth limit)"] += 1
            else:
                keep.append(d)
        dirnames[:] = keep
        dir_count += 1
        candidates += [(Path(dirpath, f), Path(dirpath, f).relative_to(root).as_posix()) for f in sorted(filenames)]
    truncated = len(candidates) > max_files
    if truncated:
        warnings.append(f"Scan limited to the first {max_files:,} of {len(candidates):,} files (General settings: max files).")
        candidates = candidates[:max_files]
    if skipped.get("(depth limit)"):
        warnings.append(f"Folders deeper than {MAX_DEPTH} levels were not scanned.")

    files: list[dict] = []
    manifests: list[tuple[str, dict]] = []
    skip_reasons: Counter = Counter()
    total = len(candidates) or 1
    for i, (full, rel) in enumerate(candidates):
        if i % 200 == 0:
            report("analyzing files", 5 + int(80 * i / total), f"{i:,} / {total:,} files")
        fname = full.name
        ext = os.path.splitext(fname)[1].lower()
        lang = LANGUAGES.get(ext) or ("Docker" if fname.lower().startswith("dockerfile") else None)
        record = {"path": rel, "size": 0, "lines": 0, "language": lang, "roles": []}
        reason = None
        if is_link(full) and not is_inside(root, full):
            reason = "link outside root"
        elif is_sensitive(fname):
            reason = "secret file (never read)"
            record["sensitive"] = True
        else:
            try:
                record["size"] = full.stat().st_size
            except OSError:
                reason = "unreadable"
        if not reason and (lang or config_description(rel)):
            if record["size"] > max_bytes:
                reason = "too large"
            else:
                text, reason = read_text(full)
                if text is not None:
                    record["lines"] = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
                    if lang and lang not in NON_CODE:
                        facts = detect_file(rel, lang, text)
                        record.update({k: v for k, v in facts.items() if v})
                        sym = symbolmod.extract(lang, text)
                        if sym["symbols"]:
                            record["symbols"], record["symbol_method"] = sym["symbols"], sym["method"]
                        if "py" in sym:
                            record["py"] = sym["py"]
                            for ep in record.get("endpoints", []):  # the AST knows the real handler of each decorator
                                ep.update(sym["py"]["routes"].get(ep["line"], {}))
                    if (m := parse_manifest(rel, text)) is not None:
                        manifests.append((rel, m))
        if reason:
            record["skipped"] = reason
            skip_reasons[reason] += 1
        files.append(record)
    if skip_reasons.get("unreadable"):
        warnings.append(f"{skip_reasons['unreadable']} file(s) could not be read (permissions or locks).")

    report("detecting frameworks", 87, "Reading manifests")
    packages = build_packages(manifests)
    languages = language_stats(files)
    frameworks = []
    seen = set()
    for pkg in packages:
        for fw in pkg["frameworks"]:
            if fw["name"] not in seen:
                seen.add(fw["name"])
                frameworks.append({**fw, "package": pkg["path"]})
    names = {f["path"].rsplit("/", 1)[-1].lower() for f in files}
    if any(n.startswith("dockerfile") for n in names):
        frameworks.append({"name": "Docker", "category": "infra", "evidence": "Dockerfile present", "package": "."})
    if any(f["path"].startswith(".github/workflows/") for f in files):
        frameworks.append({"name": "GitHub Actions", "category": "infra", "evidence": ".github/workflows present", "package": "."})

    report("building relationships", 92, "Resolving imports and architecture")
    config_files = [{"path": f["path"], "description": d} for f in files if (d := config_description(f["path"]))]
    analysis = analyzer.analyze(files, packages, complete=not truncated)
    for f in files:
        f.pop("py", None)  # raw AST call data is folded into relationships; not persisted
    code_files = [f for f in files if f["language"] and f["language"] not in NON_CODE]
    return {
        "schema_version": SCHEMA_VERSION,
        "root_path": str(root),
        "name": root.name,
        "status": "partial" if (truncated or skip_reasons.get("unreadable")) else "completed",
        "warnings": warnings,
        "stats": {
            "files": len(files),
            "directories": dir_count,
            "lines": sum(f["lines"] for f in files),
            "code_files": len(code_files),
            "code_lines": sum(f["lines"] for f in code_files),
            "size_bytes": sum(f["size"] for f in files),
            "skipped_dirs": dict(skipped),
            "skipped_files": dict(skip_reasons),
            "truncated": truncated,
            "endpoints": len(analysis["endpoints"]),
            "modules": len(analysis["modules"]),
            "relationships": len(analysis["graph"]["relationships"]),
            "symbols": sum(len(f.get("symbols", [])) for f in files),
        },
        "languages": languages,
        "frameworks": frameworks,
        "packages": packages,
        "project_types": project_types(packages, frameworks, analysis, languages),
        "config_files": config_files,
        "files": files,
        "analysis": analysis,
    }


def build_packages(manifests: list[tuple[str, dict]]) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    for rel, m in manifests:
        folder = rel.rsplit("/", 1)[0] if "/" in rel else "."
        key = (folder, m["ecosystem"])
        pkg = merged.setdefault(
            key,
            {
                "path": folder,
                "ecosystem": m["ecosystem"],
                "manifests": [],
                "name": None,
                "dependencies": [],
                "dev_dependencies": [],
                "scripts": {},
                "meta": {},
            },
        )
        pkg["manifests"].append(rel)
        pkg["name"] = pkg["name"] or m["name"]
        pkg["dependencies"] = sorted(set(pkg["dependencies"]) | set(m["dependencies"]))
        pkg["dev_dependencies"] = sorted(set(pkg["dev_dependencies"]) | set(m["dev_dependencies"]))
        pkg["scripts"].update(m["scripts"])
        pkg["meta"].update({k: v for k, v in m["meta"].items() if v})
    packages = []
    for pkg in merged.values():
        pkg["frameworks"] = frameworks_for(pkg)
        cats = {fw["category"] for fw in pkg["frameworks"]}
        pkg["kind"] = (
            "fullstack"
            if {"frontend", "backend"} <= cats
            else "frontend"
            if "frontend" in cats
            else "backend"
            if "backend" in cats
            else "desktop"
            if "desktop" in cats
            else "cli"
            if "cli" in cats
            else "unknown"
        )
        packages.append(pkg)
    return sorted(packages, key=lambda p: (p["path"].count("/"), p["path"]))


def language_stats(files: list[dict]) -> list[dict]:
    counts: Counter = Counter()
    lines: Counter = Counter()
    for f in files:
        if f["language"] and f["language"] not in NON_CODE:
            counts[f["language"]] += 1
            lines[f["language"]] += f["lines"]
    total = sum(lines.values()) or 1
    return [
        {"name": lang, "files": counts[lang], "lines": lines[lang], "percent": round(100 * lines[lang] / total, 1)}
        for lang in sorted(counts, key=lambda k: -lines[k])
    ]


def project_types(packages, frameworks, analysis, languages) -> list[str]:
    cats = {fw["category"] for fw in frameworks}
    kinds = {m["kind"] for m in analysis["modules"]}
    types = []
    fe = [fw["name"] for fw in frameworks if fw["category"] == "frontend"][:2]
    be = [fw["name"] for fw in frameworks if fw["category"] == "backend"][:2]
    has_fe = "frontend" in cats or "frontend" in kinds
    has_be = "backend" in cats or "backend" in kinds or analysis["endpoints"]
    if has_fe and has_be:
        types.append("Full-stack web application")
    if has_fe:
        types.append("Web frontend" + (f" ({', '.join(fe)})" if fe else ""))
    if has_be:
        types.append("HTTP API / backend service" + (f" ({', '.join(be)})" if be else ""))
    if "cli" in cats or "cli" in kinds:
        types.append("Command-line / terminal application")
    if "desktop" in cats:
        types.append("Desktop application")
    if "ai" in cats:
        types.append("AI/LLM-integrated application")
    if len([p for p in packages if p["ecosystem"] != "unknown"]) > 2:
        types.append(f"Multi-package repository ({len(packages)} packages)")
    if "infra" in cats:
        types.append("Containerized / CI-enabled")
    if not types:
        types.append(f"{languages[0]['name']} project" if languages else "Unclassified project")
    return types

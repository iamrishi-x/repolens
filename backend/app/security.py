"""Filesystem safety (root validation, traversal and symlink guards) and secret handling."""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

EXAMPLE_ENV = {".env.example", ".env.sample", ".env.template"}
SENSITIVE_GLOBS = [
    ".env*",
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "*.crt",
    "*.cer",
    "*.jks",
    "*.keystore",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "credentials*",
    "secrets.*",
    "*.secret",
    ".npmrc",
    ".pypirc",
    ".netrc",
    "*.kdbx",
    "token",
    "token.*",
    "*.token",
]


class UnsafePath(ValueError):
    """A path escapes the approved project root or is not acceptable as a root."""


def validate_root(raw: str) -> Path:
    """Canonicalize a user-chosen repository folder and reject unusable roots."""
    if not raw or not raw.strip():
        raise UnsafePath("Enter a folder path.")
    path = Path(raw.strip().strip('"')).expanduser()
    if not path.is_absolute():
        raise UnsafePath("Use an absolute folder path.")
    try:
        path = path.resolve(strict=True)
    except OSError:
        raise UnsafePath(f"Folder not found: {raw}") from None
    if not path.is_dir():
        raise UnsafePath(f"Not a folder: {path}")
    if path.parent == path:
        raise UnsafePath("Refusing to scan a whole drive or filesystem root. Choose a repository folder.")
    if path == Path.home().resolve():
        raise UnsafePath("Refusing to scan your entire home folder. Choose a repository folder.")
    return path


def safe_join(root: Path, rel: str) -> Path:
    """Resolve rel inside root; raises UnsafePath on traversal or a symlink pointing outside root."""
    if not isinstance(rel, str) or "\0" in rel or Path(rel).is_absolute() or re.match(r"^[a-zA-Z]:", rel):
        raise UnsafePath("Path must be relative to the project root.")
    root = root.resolve()
    target = (root / rel).resolve()
    if target != root and root not in target.parents:
        raise UnsafePath("Path escapes the project root.")
    return target


def is_inside(root: Path, path: Path) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    return resolved == root or root in resolved.parents


def is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def is_sensitive(name: str) -> bool:
    name = name.lower()
    return name not in EXAMPLE_ENV and any(fnmatch.fnmatch(name, g) for g in SENSITIVE_GLOBS)


SECRET_ASSIGN = re.compile(
    r"""(?i)((?:api[_-]?key|secret|token|password|passwd|pwd|connection[_-]?string|private[_-]?key|access[_-]?key|credentials?)[\w.-]*["']?\s*[:=]\s*)(["'])([^"'\n]+)(["'])"""
)
SECRET_TOKENS = re.compile(
    r"sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|"
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"
)
CONFIG_VALUE = re.compile(r"""(?im)^(\s*["']?[\w.-]*(?:key|secret|token|password|pwd|connection)[\w.-]*["']?\s*[:=]\s*)(\S.*)$""")
CONFIG_EXT = re.compile(r"\.(json|ya?ml|toml|ini|properties|config|cfg|conf|xml)$", re.I)


def redact(text: str, is_config: bool = False) -> str:
    text = SECRET_TOKENS.sub("<redacted>", text)
    text = SECRET_ASSIGN.sub(r"\1\2<redacted>\4", text)
    if is_config:
        text = CONFIG_VALUE.sub(r"\1<redacted>", text)
    return text


def scrub_url(url: str) -> str:
    """Drop credentials and query values from a URL literal before it is stored or shown."""
    url = re.sub(r"(//)[^/@\s]+@", r"\1<redacted>@", url)
    return re.sub(r"([?&][^=&#]+)=[^&#]*", r"\1=<redacted>", url)


def read_safe_text(root: Path, rel: str, limit: int = 2_000_000) -> str | None:
    """Text of a file inside root with secrets redacted; None for secret files, binaries, links outside root."""
    name = rel.rsplit("/", 1)[-1]
    if is_sensitive(name):
        return None
    try:
        path = safe_join(root, rel)
        if not path.is_file() or path.stat().st_size > limit:
            return None
        data = path.read_bytes()
    except (OSError, UnsafePath):
        return None
    if b"\0" in data[:8192]:
        return None
    return redact(data.decode("utf-8", errors="replace"), bool(CONFIG_EXT.search(name)))

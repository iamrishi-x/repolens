"""Provider contract shared by the Fable adapter and the deterministic mock."""

from __future__ import annotations

from dataclasses import dataclass


class ProviderError(Exception):
    """Typed provider failure; the message is safe to show in the UI (never contains secrets).

    code: not_configured | authentication | permission | rate_limit | timeout | unavailable | invalid_request |
          refused | malformed | mock
    """

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Generation:
    text: str
    model: str
    stop_reason: str | None


class BaseProvider:
    name = "base"
    model = ""
    label = ""
    is_mock = False

    def health_check(self) -> dict:
        raise NotImplementedError

    def generate(self, system: str, messages: list[dict], max_tokens: int = 64000, effort: str | None = None) -> Generation:
        raise NotImplementedError

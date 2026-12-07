"""Deterministic mock provider: lets RepoLens run fully offline. Callers check is_mock and use static generators."""

from __future__ import annotations

from .base_provider import BaseProvider, Generation, ProviderError


class MockProvider(BaseProvider):
    name = "mock"
    model = "repolens-mock"
    label = "the offline mock provider (static analysis only, no AI)"
    is_mock = True

    def health_check(self) -> dict:
        return {"ok": True, "status": "mock", "model": self.model, "display_name": "Mock provider (offline)"}

    def generate(self, system: str, messages: list[dict], max_tokens: int = 64000, effort: str | None = None) -> Generation:
        raise ProviderError("mock", "The mock provider does not generate text; RepoLens uses deterministic output instead.")

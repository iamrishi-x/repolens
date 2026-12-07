"""Chooses the provider from settings + credentials. Secrets are never returned by any function here."""

from __future__ import annotations

from ..config import api_key, api_key_source, load_settings
from .fable_provider import FableProvider
from .mock_provider import MockProvider


def get_provider(requested: str | None = None):
    settings = load_settings()
    choice = (requested or settings["ai_provider"]).lower()
    if choice == "mock" or (choice == "auto" and not api_key()):
        return MockProvider()
    return FableProvider(
        api_key(), settings["fable_model"], settings["fable_base_url"], settings["fable_timeout_seconds"], settings["fable_effort"]
    )


def provider_status() -> dict:
    settings = load_settings()
    active = get_provider()
    return {
        "provider": active.name,
        "label": active.label,
        "model": active.model,
        "mock": active.is_mock,
        "requested": settings["ai_provider"],
        "fable_model": settings["fable_model"],
        "fable_base_url": settings["fable_base_url"] or "https://api.anthropic.com (SDK default)",
        "fable_effort": settings["fable_effort"],
        "fable_timeout_seconds": settings["fable_timeout_seconds"],
        "key_configured": bool(api_key()),
        "key_source": api_key_source(),
    }

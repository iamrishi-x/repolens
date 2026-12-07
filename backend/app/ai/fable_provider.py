"""Claude Fable 5.2 adapter, built on the official Anthropic Python SDK (verified contract, no guessed endpoints)."""

from __future__ import annotations

import anthropic

from .base_provider import BaseProvider, Generation, ProviderError


class FableProvider(BaseProvider):
    name = "fable"
    is_mock = False

    def __init__(self, api_key: str | None, model: str, base_url: str = "", timeout: float = 600, effort: str = "high"):
        self.api_key, self.model, self.base_url, self.timeout, self.effort = api_key, model, base_url, timeout, effort
        self.label = f"Claude Fable ({model})"

    def _client(self) -> anthropic.Anthropic:
        if not self.api_key:
            raise ProviderError(
                "not_configured",
                "No API key: set FABLE_API_KEY (or ANTHROPIC_API_KEY) for the backend, or enter a session key in Settings → AI Provider.",
            )
        # The SDK retries connection errors, 408/409/429 and 5xx with bounded exponential backoff (max_retries),
        # and never retries authentication or invalid-request errors.
        return anthropic.Anthropic(api_key=self.api_key, base_url=self.base_url or None, timeout=self.timeout, max_retries=2)

    def health_check(self) -> dict:
        try:
            info = self._client().models.retrieve(self.model, timeout=20)  # metadata call: no tokens generated
        except ProviderError:
            raise
        except Exception as e:  # noqa: BLE001 - mapped to typed errors below
            raise map_error(e) from e
        return {"ok": True, "status": "connected", "model": info.id, "display_name": getattr(info, "display_name", info.id)}

    def generate(self, system: str, messages: list[dict], max_tokens: int = 64000, effort: str | None = None) -> Generation:
        client = self._client()
        try:
            # Streaming avoids HTTP timeouts on long outputs; thinking is always on for Fable (no thinking param).
            with client.beta.messages.stream(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
                output_config={"effort": effort or self.effort},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",  # on a policy decline the server retries on the model's default fallback
            ) as stream:
                message = stream.get_final_message()
        except Exception as e:  # noqa: BLE001
            raise map_error(e) from e
        if message.stop_reason == "refusal":
            raise ProviderError("refused", "The model declined this request. Try rephrasing, or use the mock provider.")
        text = "".join(block.text for block in message.content if block.type == "text")
        if not text.strip():
            raise ProviderError("malformed", "The model returned an empty response.")
        return Generation(text=text, model=message.model, stop_reason=message.stop_reason)


def map_error(e: Exception) -> ProviderError:
    if isinstance(e, ProviderError):
        return e
    if isinstance(e, anthropic.AuthenticationError):
        return ProviderError("authentication", "The API key was rejected (401). Check FABLE_API_KEY / ANTHROPIC_API_KEY.")
    if isinstance(e, anthropic.PermissionDeniedError):
        return ProviderError("permission", f"This API key cannot use the configured model: {e.message}")
    if isinstance(e, anthropic.NotFoundError):
        return ProviderError("invalid_request", "Model not found. Check the model identifier in Settings → AI Provider.")
    if isinstance(e, anthropic.RateLimitError):
        return ProviderError("rate_limit", "Rate limited by the Claude API. Wait a minute and try again.")
    if isinstance(e, anthropic.BadRequestError):
        return ProviderError("invalid_request", f"The API rejected the request: {e.message}")
    if isinstance(e, anthropic.APIStatusError):
        return ProviderError("unavailable", f"Claude API error {e.status_code}. Try again later.")
    if isinstance(e, anthropic.APITimeoutError):
        return ProviderError("timeout", "The Claude API did not answer in time (FABLE_TIMEOUT_SECONDS).")
    if isinstance(e, anthropic.APIConnectionError):
        return ProviderError("unavailable", "Could not reach the Claude API (network error).")
    return ProviderError("malformed", f"Unexpected provider error: {type(e).__name__}")

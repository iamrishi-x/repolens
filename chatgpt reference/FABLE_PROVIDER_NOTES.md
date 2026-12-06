# Fable Provider Integration Notes

The name "Fable" alone is not enough to infer an API contract. Do not invent:
- Base URL
- Model identifier
- Authentication header
- Request JSON shape
- Response JSON shape
- Streaming protocol
- Rate limits or context window

## Required workflow
1. Inspect user-provided docs, installed SDKs, environment variables, or provider configuration.
2. Confirm the provider's actual API contract.
3. Implement the adapter only against verified details.
4. Keep the rest of the app provider-agnostic.
5. Add mock mode so repository analysis and deterministic docs work without credentials.

## Configuration template

Use placeholders only; adapt names to the verified provider:

```env
AI_PROVIDER=mock
FABLE_BASE_URL=
FABLE_API_KEY=
FABLE_MODEL=
FABLE_TIMEOUT_SECONDS=45
```

Do not commit a real key. Do not put secrets in Vite `VITE_` variables or frontend bundles.

## Provider behavior
- Health check should not expose secrets.
- Errors should be typed: authentication, rate limit, timeout, unavailable, malformed response.
- Retry only transient errors with bounded backoff.
- Never retry authentication or invalid-request errors indefinitely.
- Respect model context limits.
- Redact secret-like content before constructing prompts.
- Send only retrieved relevant snippets, not the full repository.
- Mark generated content as mock when using mock mode.

## If model access is not ready
Continue with deterministic generators and a mock adapter. Document the exact missing information needed to enable Fable.

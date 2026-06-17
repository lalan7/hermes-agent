"""Regression guard for #46856 — \"Provider returned error\" must be rate-limited.

When OpenRouter returns a generic ``APIError: Provider returned error``
without an HTTP status code, the error classifier must classify it as
``FailoverReason.rate_limit`` so that:
  1. The retry loop applies the rate-limit cooldown.
  2. The fallback provider survives across turns.
  3. ``restore_primary_runtime()`` does not reset to the primary
     provider immediately (cooldown > 0).

Before the fix the error fell through all known patterns and was
classified as ``unknown`` (retryable=True, should_fallback=False),
causing the fallback to reset every turn.
"""

from agent.error_classifier import classify_api_error, FailoverReason


class _FakeError(Exception):
    """Minimal exception that simulates OpenRouter's APIError shape."""

    def __init__(self, msg: str):
        self.message = msg
        super().__init__(msg)


class TestProviderReturnedErrorRateLimit:
    """Verify that OpenRouter's \"Provider returned error\" is rate-limited."""

    def test_openrouter_provider_returned_error_becomes_rate_limit(self):
        # Exact wording reported in #46856
        result = classify_api_error(
            _FakeError("Provider returned error (no HTTP status code)")
        )
        assert result.reason == FailoverReason.rate_limit
        assert result.retryable is True
        assert result.should_fallback is True

    def test_provider_returned_error_variants(self):
        """Case-insensitive match — OpenRouter may capitalise differently."""
        variants = [
            "provider returned error",
            "Provider returned error",
            "PROVIDER RETURNED ERROR",
            "APIError: Provider returned error (no HTTP status code)",
        ]
        for msg in variants:
            result = classify_api_error(_FakeError(msg))
            assert result.reason == FailoverReason.rate_limit, (
                f"Expected rate_limit for {msg!r}, got {result.reason}"
            )

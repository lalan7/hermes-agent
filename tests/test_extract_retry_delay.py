"""Tests for _extract_retry_delay_seconds absolute-datetime handling.

Covers issue #46891: credential pool retry-delay parser doesn't handle
absolute-datetime rate-limit messages like "Your limit will reset at 2026-06-01 20:46:51".
"""

import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, ".")

from agent.credential_pool import _extract_retry_delay_seconds


class TestExtractRetryDelaySeconds:
    """Test the _extract_retry_delay_seconds parser for absolute timestamps."""

    def test_relative_retry_after_seconds(self):
        """Existing: relative 'retry after N seconds' still works."""
        result = _extract_retry_delay_seconds("retry after 30 seconds")
        assert result == 30.0

    def test_quota_reset_delay_ms(self):
        """Existing: 'quotaResetDelay 500ms' still works."""
        result = _extract_retry_delay_seconds("quotaResetDelay 500ms")
        assert result == 0.5

    def test_relative_resets_in_minutes(self):
        """Existing: 'resets in 5 min' still works."""
        result = _extract_retry_delay_seconds("resets in 5 min")
        assert result == 300

    def test_relative_resets_in_hours(self):
        """Existing: 'resets in 2 hr' still works."""
        result = _extract_retry_delay_seconds("resets in 2 hr")
        assert result == 7200

    def test_relative_resets_in_hours_and_minutes(self):
        """Existing: 'resets in 1hr 30min' still works."""
        result = _extract_retry_delay_seconds("resets in 1hr 30min")
        assert result == 5400

    def test_absolute_future_reset_at_space_separator(self):
        """New: 'Your limit will reset at 2026-06-01 20:46:51' (space-separated)."""
        future_dt = datetime.now() + timedelta(minutes=30)
        msg = f"Your limit will reset at {future_dt:%Y-%m-%d %H:%M:%S}"
        result = _extract_retry_delay_seconds(msg)
        assert result is not None
        assert 1700 < result < 1900  # ~30 min = 1800s (±10% tolerance)

    def test_absolute_future_reset_at_t_separator(self):
        """New: 'Your limit will reset at 2026-06-01T20:46:51' (T-separated)."""
        future_dt = datetime.now() + timedelta(minutes=60)
        msg = f"Your limit will reset at {future_dt:%Y-%m-%dT%H:%M:%S}"
        result = _extract_retry_delay_seconds(msg)
        assert result is not None
        assert 3400 < result < 3600  # ~60 min = 3600s

    def test_absolute_past_reset(self):
        """If reset time is in the past, parser should return None (already expired)."""
        past_dt = datetime.now() - timedelta(hours=1)
        msg = f"Your limit will reset at {past_dt:%Y-%m-%d %H:%M:%S}"
        result = _extract_retry_delay_seconds(msg)
        assert result is None

    def test_absolute_invalid_format(self):
        """Malformed timestamps should return None gracefully."""
        result = _extract_retry_delay_seconds("Your limit will reset at not-a-date")
        assert result is None

    def test_empty_message(self):
        """Empty message returns None."""
        result = _extract_retry_delay_seconds("")
        assert result is None

    def test_none_like_message(self):
        """None message returns None."""
        result = _extract_retry_delay_seconds(None)
        assert result is None

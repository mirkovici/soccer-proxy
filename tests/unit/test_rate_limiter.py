"""Unit tests for the sliding-window rate limiter in OpenLigaAdapter."""

import time

import pytest

from config import Settings
from providers.base import RateLimitError
from providers.openliga import OpenLigaAdapter


def _adapter(max_calls: int = 5, period: float = 60.0) -> OpenLigaAdapter:
    return OpenLigaAdapter(
        Settings(
            PROVIDER="openliga",
            RATE_LIMIT_MAX_CALLS=max_calls,
            RATE_LIMIT_PERIOD=period,
            RETRY_MAX_ATTEMPTS=1,
            RETRY_BASE_DELAY=0.0,
            RETRY_MAX_DELAY=0.0,
        )
    )


class TestRateLimiterBasic:
    def test_single_call_within_limit(self):
        adapter = _adapter(max_calls=5)
        adapter._check_rate_limit()  # must not raise

    def test_calls_up_to_limit_all_pass(self):
        adapter = _adapter(max_calls=3)
        for _ in range(3):
            adapter._check_rate_limit()  # none should raise

    def test_call_at_limit_plus_one_raises(self):
        adapter = _adapter(max_calls=2)
        adapter._check_rate_limit()
        adapter._check_rate_limit()
        with pytest.raises(RateLimitError):
            adapter._check_rate_limit()

    def test_error_message_contains_limit(self):
        adapter = _adapter(max_calls=1)
        adapter._check_rate_limit()
        with pytest.raises(RateLimitError, match="Rate limit exceeded"):
            adapter._check_rate_limit()


class TestRateLimiterSlidingWindow:
    def test_old_calls_evicted_from_window(self):
        """Calls older than RATE_LIMIT_PERIOD should not count."""
        adapter = _adapter(max_calls=2, period=60.0)
        # Manually inject two timestamps that are already outside the window
        old = time.monotonic() - 70.0
        adapter._call_times.append(old)
        adapter._call_times.append(old)
        # Both are expired, so we should have room for 2 new calls
        adapter._check_rate_limit()
        adapter._check_rate_limit()

    def test_mixed_old_and_new_calls(self):
        """Only in-window calls count toward the limit."""
        adapter = _adapter(max_calls=2, period=60.0)
        # One old (expired) call + one recent call → 1 in window → room for 1 more
        adapter._call_times.append(time.monotonic() - 70.0)
        adapter._call_times.append(time.monotonic() - 1.0)
        adapter._check_rate_limit()  # second active call — should pass
        with pytest.raises(RateLimitError):
            adapter._check_rate_limit()  # third active call — should fail

    def test_thread_safety_no_race(self):
        """Call _check_rate_limit from multiple threads; no exception should propagate unexpectedly."""
        import threading
        adapter = _adapter(max_calls=100)
        errors = []

        def call():
            try:
                adapter._check_rate_limit()
            except RateLimitError:
                errors.append(1)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=call) for _ in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # None of the errors should be non-RateLimitError
        non_rate = [e for e in errors if not isinstance(e, int)]
        assert non_rate == [], f"Unexpected exceptions: {non_rate}"


class TestRateLimiterLimit1:
    def test_limit_1_second_call_blocked(self):
        adapter = _adapter(max_calls=1)
        adapter._check_rate_limit()
        with pytest.raises(RateLimitError):
            adapter._check_rate_limit()

    def test_limit_0_always_raises(self):
        adapter = _adapter(max_calls=0)
        with pytest.raises(RateLimitError):
            adapter._check_rate_limit()

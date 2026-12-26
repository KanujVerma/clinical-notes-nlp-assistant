"""Tests for the per-session rate limiter."""

import time
from collections import deque

from backend.utils.rate_limit import SessionRateLimiter, check_rate_limit


def test_first_call_allowed():
    """First call to a new session should be allowed."""
    limiter = SessionRateLimiter()
    allowed, retry_after = limiter.check("session-1")
    assert allowed is True
    assert retry_after == 0


def test_calls_within_limit_allowed():
    """All calls up to the limit should be allowed."""
    limiter = SessionRateLimiter()
    session_id = "session-2"

    for i in range(20):
        allowed, retry_after = limiter.check(session_id)
        assert allowed is True, f"Call {i+1} should be allowed"
        assert retry_after == 0, f"Call {i+1} should have retry_after=0"


def test_call_at_limit_denied():
    """The 21st call (over the default limit of 20) should be denied with retry_after >= 1."""
    limiter = SessionRateLimiter()
    session_id = "session-3"

    for _ in range(20):
        allowed, _ = limiter.check(session_id)
        assert allowed is True

    allowed, retry_after = limiter.check(session_id)
    assert allowed is False
    assert retry_after >= 1


def test_different_sessions_are_independent():
    """Rate limits for different sessions should not affect each other."""
    limiter = SessionRateLimiter()

    for _ in range(20):
        limiter.check("session-a")

    allowed_a, _ = limiter.check("session-a")
    assert allowed_a is False

    allowed_b, retry_after_b = limiter.check("session-b")
    assert allowed_b is True
    assert retry_after_b == 0


def test_old_timestamps_evicted():
    """Timestamps older than window_s should be evicted, allowing new calls."""
    limiter = SessionRateLimiter()
    session_id = "session-5"

    old_time = time.time() - 2
    limiter._sessions[session_id] = deque([old_time] * 20)

    allowed, retry_after = limiter.check(session_id, limit=20, window_s=1)
    assert allowed is True, "Old timestamps should be evicted, allowing the call"
    assert retry_after == 0


def test_module_level_check_rate_limit():
    """The module-level check_rate_limit() function should use the singleton."""
    allowed_1, retry_after_1 = check_rate_limit("session-module-1")
    assert allowed_1 is True
    assert retry_after_1 == 0

    for _ in range(19):
        allowed, _ = check_rate_limit("session-module-1")
        assert allowed is True

    allowed_21, retry_after_21 = check_rate_limit("session-module-1")
    assert allowed_21 is False
    assert retry_after_21 >= 1

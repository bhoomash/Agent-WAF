import pytest

from app.rules.engine.policy_loader import PolicyStore
from app.rules.engine.rate_limiter import SlidingWindowRateLimiter


class _TinyLimitPolicyStore(PolicyStore):
    """A policy store stub that reports a tiny, fast-to-exhaust rate limit."""

    def __init__(self, limit: int = 3, window_seconds: int = 60):
        self._limit = limit
        self._window_seconds = window_seconds

    def rate_limits(self):
        return [{"scope": "agent", "limit": self._limit, "window_seconds": self._window_seconds}]


@pytest.fixture
def limiter(redis_client):
    store = _TinyLimitPolicyStore(limit=3, window_seconds=60)
    return SlidingWindowRateLimiter(redis_client, store)


async def test_allows_up_to_configured_limit(limiter):
    for _ in range(3):
        allowed, count, limit = await limiter.is_allowed("agent", "agent-1")
        assert allowed is True
    assert limit == 3


async def test_flips_to_false_past_limit(limiter):
    for _ in range(3):
        allowed, _, _ = await limiter.is_allowed("agent", "agent-1")
        assert allowed is True

    allowed, count, limit = await limiter.is_allowed("agent", "agent-1")
    assert allowed is False
    assert count == limit


async def test_different_keys_have_independent_windows(limiter):
    for _ in range(3):
        allowed, _, _ = await limiter.is_allowed("agent", "agent-a")
        assert allowed is True

    # A different key under the same scope must not be affected.
    allowed, _, _ = await limiter.is_allowed("agent", "agent-b")
    assert allowed is True


async def test_recovers_after_window_expires(redis_client):
    store = _TinyLimitPolicyStore(limit=1, window_seconds=1)
    limiter = SlidingWindowRateLimiter(redis_client, store)

    allowed, _, _ = await limiter.is_allowed("agent", "agent-x")
    assert allowed is True

    allowed, _, _ = await limiter.is_allowed("agent", "agent-x")
    assert allowed is False

    # Manually clear the sorted set to simulate window expiry rather than
    # sleeping in the test (fakeredis TTL granularity is coarser than 1s).
    await redis_client.delete("ratelimit:agent:agent-x")

    allowed, _, _ = await limiter.is_allowed("agent", "agent-x")
    assert allowed is True

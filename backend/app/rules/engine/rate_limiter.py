import time
import uuid

from redis.asyncio import Redis

from app.rules.engine.policy_loader import PolicyStore

_DEFAULT_WINDOW_SECONDS = 60
_DEFAULT_LIMIT = 100


class SlidingWindowRateLimiter:
    def __init__(self, redis: Redis, policy_store: PolicyStore) -> None:
        self._redis = redis
        self._policy_store = policy_store

    def _config_for_scope(self, scope: str) -> tuple[int, int]:
        for entry in self._policy_store.rate_limits():
            if entry.get("scope") == scope:
                return entry.get("limit", _DEFAULT_LIMIT), entry.get(
                    "window_seconds", _DEFAULT_WINDOW_SECONDS
                )
        return _DEFAULT_LIMIT, _DEFAULT_WINDOW_SECONDS

    async def is_allowed(self, scope: str, key: str) -> tuple[bool, int, int]:
        limit, window_seconds = self._config_for_scope(scope)
        redis_key = f"ratelimit:{scope}:{key}"
        now = time.time()
        window_start = now - window_seconds
        member = f"{now}:{uuid.uuid4().hex}"

        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(redis_key, 0, window_start)
        pipe.zadd(redis_key, {member: now})
        pipe.zcard(redis_key)
        pipe.expire(redis_key, window_seconds)
        results = await pipe.execute()

        current_count = int(results[2])
        allowed = current_count <= limit

        if not allowed:
            await self._redis.zrem(redis_key, member)
            current_count -= 1

        return allowed, current_count, limit

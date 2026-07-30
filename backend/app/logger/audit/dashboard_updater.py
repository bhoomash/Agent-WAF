import json
import time
from typing import Any

from redis.asyncio import Redis

from app.database.redis_client import get_redis

_KEY_PREFIX = "waf:dashboard:"

_TOTAL_REQUESTS = f"{_KEY_PREFIX}total_requests"
_DECISION_COUNTS = f"{_KEY_PREFIX}decision_counts"
_THREATS_DETECTED = f"{_KEY_PREFIX}threats_detected"
_RATE_LIMIT_VIOLATIONS = f"{_KEY_PREFIX}rate_limit_violations"
_INJECTION_ATTEMPTS = f"{_KEY_PREFIX}injection_attempts"
_POLICY_HITS = f"{_KEY_PREFIX}policy_hits"
_RESPONSE_TIME_SUM = f"{_KEY_PREFIX}response_time_sum_ms"
_RESPONSE_TIME_COUNT = f"{_KEY_PREFIX}response_time_count"
_TOP_AGENTS = f"{_KEY_PREFIX}top_agents"
_TOP_TOOLS = f"{_KEY_PREFIX}top_tools"
_TIMESERIES = f"{_KEY_PREFIX}recent_requests_timeseries"

_TIMESERIES_MAX_LEN = 200

_DECISION_FIELD_MAP = {
    "allow": "allowed",
    "allowed": "allowed",
    "block": "blocked",
    "blocked": "blocked",
    "confirm": "confirm",
    "confirmation_required": "confirm",
}


class DashboardUpdater:
    """Maintains realtime dashboard counters in Redis. This is the live,
    request-path counterpart to the historical Postgres rollup table
    (DashboardMetric).
    """

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def record_request(
        self,
        *,
        decision: str,
        agent_id: str | None,
        tool: str,
        risk_score: int,
        execution_time_ms: float,
        is_injection_attempt: bool,
        is_rate_limited: bool,
        matched_rule_count: int = 0,
    ) -> None:
        decision_field = _DECISION_FIELD_MAP.get(decision.lower(), decision.lower())

        pipe = self._redis.pipeline()
        pipe.incr(_TOTAL_REQUESTS)
        pipe.hincrby(_DECISION_COUNTS, decision_field, 1)
        pipe.incrbyfloat(_RESPONSE_TIME_SUM, execution_time_ms)
        pipe.incr(_RESPONSE_TIME_COUNT)

        if is_rate_limited:
            pipe.incr(_RATE_LIMIT_VIOLATIONS)
        if is_injection_attempt:
            pipe.incr(_INJECTION_ATTEMPTS)
        if is_injection_attempt or decision_field == "blocked":
            pipe.incr(_THREATS_DETECTED)
        if matched_rule_count and matched_rule_count > 0:
            pipe.incr(_POLICY_HITS)

        if agent_id:
            pipe.zincrby(_TOP_AGENTS, 1, agent_id)
        if tool:
            pipe.zincrby(_TOP_TOOLS, 1, tool)

        blob = json.dumps(
            {
                "timestamp": time.time(),
                "decision": decision,
                "risk_score": risk_score,
            }
        )
        pipe.lpush(_TIMESERIES, blob)
        pipe.ltrim(_TIMESERIES, 0, _TIMESERIES_MAX_LEN - 1)

        await pipe.execute()

    async def get_summary(self) -> dict[str, Any]:
        pipe = self._redis.pipeline()
        pipe.get(_TOTAL_REQUESTS)
        pipe.hgetall(_DECISION_COUNTS)
        pipe.get(_THREATS_DETECTED)
        pipe.get(_RATE_LIMIT_VIOLATIONS)
        pipe.get(_INJECTION_ATTEMPTS)
        pipe.get(_POLICY_HITS)
        pipe.get(_RESPONSE_TIME_SUM)
        pipe.get(_RESPONSE_TIME_COUNT)
        pipe.zcard(_TOP_AGENTS)
        (
            total_requests_raw,
            decision_counts,
            threats_detected_raw,
            rate_limit_raw,
            injection_raw,
            policy_hits_raw,
            rt_sum_raw,
            rt_count_raw,
            active_sessions_raw,
        ) = await pipe.execute()

        decision_counts = decision_counts or {}
        rt_sum = float(rt_sum_raw) if rt_sum_raw else 0.0
        rt_count = int(rt_count_raw) if rt_count_raw else 0
        average_response_time_ms = (rt_sum / rt_count) if rt_count > 0 else 0.0

        return {
            "total_requests": int(total_requests_raw) if total_requests_raw else 0,
            "allowed": int(decision_counts.get("allowed", 0)),
            "blocked": int(decision_counts.get("blocked", 0)),
            "confirmations_required": int(decision_counts.get("confirm", 0)),
            "threats_detected": int(threats_detected_raw) if threats_detected_raw else 0,
            "rate_limit_violations": int(rate_limit_raw) if rate_limit_raw else 0,
            "injection_attempts": int(injection_raw) if injection_raw else 0,
            "average_response_time_ms": average_response_time_ms,
            "active_sessions": int(active_sessions_raw) if active_sessions_raw else 0,
            "policy_hits": int(policy_hits_raw) if policy_hits_raw else 0,
        }

    async def get_top(self, key: str, n: int = 10) -> list[tuple[str, int]]:
        redis_key = _TOP_AGENTS if key == "top_agents" else _TOP_TOOLS if key == "top_tools" else f"{_KEY_PREFIX}{key}"
        results = await self._redis.zrevrange(redis_key, 0, n - 1, withscores=True)
        return [(member, int(score)) for member, score in results]

    async def get_timeseries(self, n: int = 50) -> list[dict[str, Any]]:
        raw_items = await self._redis.lrange(_TIMESERIES, 0, n - 1)
        return [json.loads(item) for item in raw_items]


_dashboard_updater: DashboardUpdater | None = None


def get_dashboard_updater() -> DashboardUpdater:
    global _dashboard_updater
    if _dashboard_updater is None:
        _dashboard_updater = DashboardUpdater(get_redis())
    return _dashboard_updater

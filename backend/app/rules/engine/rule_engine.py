import uuid
from dataclasses import dataclass, field

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.violation import RuleViolation
from app.database.redis_client import get_redis
from app.rules.engine import tool_rules
from app.rules.engine.policy_loader import PolicyStore, get_policy_store
from app.rules.engine.rate_limiter import SlidingWindowRateLimiter
from app.rules.engine.sequence import SequenceEngine
from app.rules.validators.injection import InjectionValidator
from app.rules.validators.scope import ScopeValidator


@dataclass
class RuleEvalContext:
    agent_id: str | None
    user_id: str | None
    session_id: str | None
    department: str | None
    tool: str
    action_type: str
    parameters: dict
    correlation_id: str


@dataclass
class RuleEvalResult:
    violations: list[dict] = field(default_factory=list)
    matched_rule_names: list[str] = field(default_factory=list)
    tool_allowed: bool = True
    tool_block_reason: str | None = None
    rate_limited: bool = False
    rate_limit_detail: dict = field(default_factory=dict)
    sequence_ok: bool = True
    sequence_error: str | None = None


class RuleEngine:
    def __init__(self, policy_store: PolicyStore, redis: Redis) -> None:
        self._policy_store = policy_store
        self._redis = redis
        self._injection_validator = InjectionValidator(policy_store)
        self._scope_validator = ScopeValidator(policy_store)
        self._rate_limiter = SlidingWindowRateLimiter(redis, policy_store)
        self._sequence_engine = SequenceEngine(policy_store)

    async def evaluate(
        self, db: AsyncSession, redis: Redis, ctx: RuleEvalContext
    ) -> RuleEvalResult:
        result = RuleEvalResult()

        tool_allowed, tool_block_reason = tool_rules.check_tool_allowed(
            self._policy_store, ctx.tool
        )
        if tool_allowed and ctx.department is not None:
            tool_allowed, tool_block_reason = tool_rules.check_department_permission(
                self._policy_store, ctx.department, ctx.tool
            )
        result.tool_allowed = tool_allowed
        result.tool_block_reason = tool_block_reason

        for scope, key in (
            ("agent", ctx.agent_id),
            ("user", ctx.user_id),
            ("session", ctx.session_id),
        ):
            if not key:
                continue
            allowed, current_count, limit = await self._rate_limiter.is_allowed(scope, key)
            if not allowed:
                result.rate_limited = True
                result.rate_limit_detail = {
                    "scope": scope,
                    "key": key,
                    "current_count": current_count,
                    "limit": limit,
                }
                break

        injection_violations = self._injection_validator.scan(ctx.parameters)
        scope_violations = self._scope_validator.check(ctx.parameters)
        result.violations = injection_violations + scope_violations
        result.matched_rule_names = [v["rule_name"] for v in result.violations]

        if ctx.session_id:
            for sequence_cfg in self._policy_store.sequence_rules():
                ok, error = await self._sequence_engine.check_step(
                    db, redis, ctx.session_id, sequence_cfg["name"], ctx.tool
                )
                if not ok:
                    result.sequence_ok = False
                    result.sequence_error = error
                    break

        agent_uuid: uuid.UUID | None = None
        if ctx.agent_id:
            try:
                agent_uuid = uuid.UUID(str(ctx.agent_id))
            except (ValueError, TypeError):
                agent_uuid = None

        for violation in result.violations:
            db.add(
                RuleViolation(
                    rule_id=None,
                    tool_execution_id=None,
                    agent_id=agent_uuid,
                    rule_name=violation["rule_name"],
                    rule_type=violation["rule_type"],
                    severity=violation["severity"],
                    details=violation,
                    correlation_id=ctx.correlation_id,
                )
            )

        return result


_rule_engine: RuleEngine | None = None


def get_rule_engine() -> RuleEngine:
    global _rule_engine
    if _rule_engine is None:
        _rule_engine = RuleEngine(get_policy_store(), get_redis())
    return _rule_engine

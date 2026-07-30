from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.database.models.enums import Decision
from app.rules.engine.policy_loader import get_policy_store

if TYPE_CHECKING:
    from app.rules.engine.rule_engine import RuleEvalResult


@dataclass
class DecisionInput:
    risk_score: int
    risk_category: str
    permission_allowed: bool
    permission_reason: str | None
    rule_eval: "RuleEvalResult"


@dataclass
class DecisionOutput:
    decision: str
    reason: str
    requires_confirmation: bool


class DecisionEngine:
    def __init__(self) -> None:
        self._policy_store = get_policy_store()

    def decide(self, decision_input: DecisionInput) -> DecisionOutput:
        rule_eval = decision_input.rule_eval

        if not rule_eval.tool_allowed:
            reason = rule_eval.tool_block_reason or "tool is not allowed by policy"
            return DecisionOutput(decision=Decision.BLOCK.value, reason=reason, requires_confirmation=False)

        if not rule_eval.sequence_ok:
            reason = rule_eval.sequence_error or "action sequence violates policy"
            return DecisionOutput(decision=Decision.BLOCK.value, reason=reason, requires_confirmation=False)

        if not decision_input.permission_allowed:
            reason = decision_input.permission_reason or "agent lacks permission for this action"
            return DecisionOutput(decision=Decision.BLOCK.value, reason=reason, requires_confirmation=False)

        if rule_eval.rate_limited:
            detail = rule_eval.rate_limit_detail or {}
            reason = f"rate limit exceeded: {detail}" if detail else "rate limit exceeded"
            return DecisionOutput(decision=Decision.BLOCK.value, reason=reason, requires_confirmation=False)

        thresholds = self._policy_store.decision_thresholds()
        auto_allow_below = thresholds.get("auto_allow_below", 30)
        require_confirmation_below = thresholds.get("require_confirmation_below", 60)
        block_at_or_above = thresholds.get("block_at_or_above", 60)

        risk_score = decision_input.risk_score

        if risk_score >= block_at_or_above:
            return DecisionOutput(
                decision=Decision.BLOCK.value,
                reason=f"risk score {risk_score} is at or above block threshold {block_at_or_above}",
                requires_confirmation=False,
            )

        if risk_score < auto_allow_below:
            return DecisionOutput(
                decision=Decision.ALLOW.value,
                reason=f"risk score {risk_score} is below auto-allow threshold {auto_allow_below}",
                requires_confirmation=False,
            )

        if risk_score < require_confirmation_below:
            return DecisionOutput(
                decision=Decision.CONFIRM.value,
                reason=f"risk score {risk_score} requires confirmation "
                f"(between {auto_allow_below} and {require_confirmation_below})",
                requires_confirmation=True,
            )

        return DecisionOutput(
            decision=Decision.BLOCK.value,
            reason=f"risk score {risk_score} is at or above block threshold {block_at_or_above}",
            requires_confirmation=False,
        )


_decision_engine: DecisionEngine | None = None


def get_decision_engine() -> DecisionEngine:
    global _decision_engine
    if _decision_engine is None:
        _decision_engine = DecisionEngine()
    return _decision_engine

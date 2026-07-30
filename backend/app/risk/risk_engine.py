from dataclasses import dataclass, field

from app.rules.engine.policy_loader import get_policy_store


@dataclass
class RiskFactors:
    action_type: str
    tool_allowed: bool
    violations: list[dict] = field(default_factory=list)
    agent_trust_score: int = 100
    historical_violation_count: int = 0
    frequency_last_hour: int = 0


class RiskEngine:
    def __init__(self) -> None:
        self._policy_store = get_policy_store()

    def calculate(self, factors: RiskFactors) -> tuple[int, str]:
        action_risk_scores = self._policy_store.action_risk_scores()
        base_score = float(action_risk_scores.get(factors.action_type, 0))

        violation_weights = [int(v.get("risk_weight", 0)) for v in factors.violations]
        violation_score = min(sum(violation_weights), 100) if violation_weights else 0

        score = base_score + violation_score

        if not factors.tool_allowed:
            score += 100

        if factors.agent_trust_score > 100:
            score -= min((factors.agent_trust_score - 100) * 0.1, 10)
        elif factors.agent_trust_score < 50:
            score += (50 - factors.agent_trust_score) * 0.3

        historical_penalty = min(factors.historical_violation_count * 2, 10)
        frequency_penalty = min(factors.frequency_last_hour * 0.5, 5)
        score += min(historical_penalty + frequency_penalty, 15)

        risk_score = max(0, min(100, round(score)))
        risk_category = self._categorize(risk_score)
        return risk_score, risk_category

    def _categorize(self, risk_score: int) -> str:
        risk_categories = self._policy_store.risk_categories()
        for category, bounds in risk_categories.items():
            if len(bounds) == 2 and bounds[0] <= risk_score <= bounds[1]:
                return category
        if risk_score <= 30:
            return "low"
        if risk_score <= 60:
            return "medium"
        return "high"


_risk_engine: RiskEngine | None = None


def get_risk_engine() -> RiskEngine:
    global _risk_engine
    if _risk_engine is None:
        _risk_engine = RiskEngine()
    return _risk_engine

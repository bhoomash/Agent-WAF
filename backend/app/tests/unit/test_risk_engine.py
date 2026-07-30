import pytest

from app.risk.risk_engine import RiskEngine, RiskFactors
from app.rules.engine.policy_loader import get_policy_store


@pytest.fixture
def engine():
    return RiskEngine()


def test_read_with_no_violations_is_low_risk(engine):
    score, category = engine.calculate(RiskFactors(action_type="read", tool_allowed=True, violations=[]))
    assert category == "low"
    assert score < 30


def test_delete_all_is_high_risk(engine):
    score, category = engine.calculate(
        RiskFactors(action_type="delete_all", tool_allowed=True, violations=[])
    )
    assert category == "high"
    assert score >= 61


def test_tool_not_allowed_forces_high_risk(engine):
    score, category = engine.calculate(RiskFactors(action_type="read", tool_allowed=False, violations=[]))
    assert category == "high"
    assert score >= 60


def test_score_clamps_to_100_even_with_many_violations(engine):
    violations = [{"risk_weight": 100} for _ in range(10)]
    score, category = engine.calculate(
        RiskFactors(action_type="delete_all", tool_allowed=False, violations=violations)
    )
    assert score == 100
    assert category == "high"


def test_score_never_negative(engine):
    score, category = engine.calculate(
        RiskFactors(action_type="read", tool_allowed=True, violations=[], agent_trust_score=1000)
    )
    assert score >= 0


@pytest.mark.parametrize(
    "action_type,expected_category",
    [
        ("read", "low"),
        ("create", "low"),
        ("update", "medium"),
        ("delete", "high"),
        ("execute", "medium"),
    ],
)
def test_action_risk_scores_map_to_expected_category(engine, action_type, expected_category):
    score, category = engine.calculate(RiskFactors(action_type=action_type, tool_allowed=True, violations=[]))
    assert category == expected_category, f"{action_type} scored {score} -> {category}"


def test_risk_category_boundaries_match_rules_yaml(engine):
    categories = get_policy_store().risk_categories()
    assert categories["low"] == [0, 30]
    assert categories["medium"] == [31, 60]
    assert categories["high"] == [61, 100]

    assert engine._categorize(0) == "low"
    assert engine._categorize(30) == "low"
    assert engine._categorize(31) == "medium"
    assert engine._categorize(60) == "medium"
    assert engine._categorize(61) == "high"
    assert engine._categorize(100) == "high"


def test_high_historical_violations_increase_score(engine):
    low_score, _ = engine.calculate(
        RiskFactors(action_type="read", tool_allowed=True, violations=[], historical_violation_count=0)
    )
    high_score, _ = engine.calculate(
        RiskFactors(action_type="read", tool_allowed=True, violations=[], historical_violation_count=20)
    )
    assert high_score >= low_score

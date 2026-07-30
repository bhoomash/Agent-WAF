import pytest

from app.policy.decision_engine import DecisionEngine, DecisionInput
from app.rules.engine.rule_engine import RuleEvalResult


@pytest.fixture
def engine():
    return DecisionEngine()


def _rule_eval(**overrides) -> RuleEvalResult:
    defaults = dict(
        violations=[],
        matched_rule_names=[],
        tool_allowed=True,
        tool_block_reason=None,
        rate_limited=False,
        rate_limit_detail={},
        sequence_ok=True,
        sequence_error=None,
    )
    defaults.update(overrides)
    return RuleEvalResult(**defaults)


def test_tool_blocked_forces_block_regardless_of_score(engine):
    result = engine.decide(
        DecisionInput(
            risk_score=0,
            risk_category="low",
            permission_allowed=True,
            permission_reason=None,
            rule_eval=_rule_eval(tool_allowed=False, tool_block_reason="blocked tool"),
        )
    )
    assert result.decision == "block"
    assert "blocked tool" in result.reason


def test_sequence_violation_forces_block(engine):
    result = engine.decide(
        DecisionInput(
            risk_score=0,
            risk_category="low",
            permission_allowed=True,
            permission_reason=None,
            rule_eval=_rule_eval(sequence_ok=False, sequence_error="bad order"),
        )
    )
    assert result.decision == "block"
    assert "bad order" in result.reason


def test_permission_denied_forces_block(engine):
    result = engine.decide(
        DecisionInput(
            risk_score=0,
            risk_category="low",
            permission_allowed=False,
            permission_reason="no grant",
            rule_eval=_rule_eval(),
        )
    )
    assert result.decision == "block"
    assert "no grant" in result.reason


def test_rate_limited_forces_block(engine):
    result = engine.decide(
        DecisionInput(
            risk_score=0,
            risk_category="low",
            permission_allowed=True,
            permission_reason=None,
            rule_eval=_rule_eval(rate_limited=True, rate_limit_detail={"scope": "agent"}),
        )
    )
    assert result.decision == "block"


@pytest.mark.parametrize("score", [0, 10, 29])
def test_low_score_allows(engine, score):
    result = engine.decide(
        DecisionInput(
            risk_score=score,
            risk_category="low",
            permission_allowed=True,
            permission_reason=None,
            rule_eval=_rule_eval(),
        )
    )
    assert result.decision == "allow"
    assert result.requires_confirmation is False


@pytest.mark.parametrize("score", [30, 45, 59])
def test_medium_score_requires_confirmation(engine, score):
    result = engine.decide(
        DecisionInput(
            risk_score=score,
            risk_category="medium",
            permission_allowed=True,
            permission_reason=None,
            rule_eval=_rule_eval(),
        )
    )
    assert result.decision == "confirm"
    assert result.requires_confirmation is True


@pytest.mark.parametrize("score", [60, 75, 100])
def test_high_score_blocks(engine, score):
    result = engine.decide(
        DecisionInput(
            risk_score=score,
            risk_category="high",
            permission_allowed=True,
            permission_reason=None,
            rule_eval=_rule_eval(),
        )
    )
    assert result.decision == "block"
    assert result.requires_confirmation is False

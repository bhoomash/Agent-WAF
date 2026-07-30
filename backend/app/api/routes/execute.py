import time
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_agent
from app.database.models.audit import ToolExecution
from app.database.models.enums import ToolExecutionStatus
from app.database.models.user import Agent
from app.database.redis_client import get_redis
from app.database.session import get_db
from app.logger.audit.audit_logger import get_audit_logger
from app.logger.audit.dashboard_updater import get_dashboard_updater
from app.monitoring.metrics.prometheus_metrics import (
    waf_rate_limit_exceeded_total,
    waf_request_duration_seconds,
    waf_requests_total,
    waf_risk_score,
    waf_rule_violations_total,
)
from app.policy.decision_engine import DecisionInput, get_decision_engine
from app.risk.permission_checker import check_agent_permission
from app.risk.risk_engine import RiskFactors, get_risk_engine
from app.rules.engine.rule_engine import RuleEvalContext, get_rule_engine
from app.schemas.execution import ConfirmationRequest, ExecuteRequest, ExecuteResponse
from app.services.tools.registry import execute_tool
from app.websocket.events import broadcast_alert, broadcast_log_entry

router = APIRouter()

INJECTION_RULE_TYPES = {
    "sql_injection",
    "prompt_injection",
    "command_injection",
    "xss",
    "directory_traversal",
}


async def _finalize(
    db: AsyncSession,
    request: Request,
    *,
    tool_execution: ToolExecution,
    agent: Agent,
    session_id: str | None,
    tool: str,
    action_type: str,
    parameters: dict,
    correlation_id: str,
    matched_rules: list[str],
    violations: list[dict],
    rate_limited: bool,
    decision: str,
    risk_score: int,
    risk_category: str,
    status: str,
    result: dict | None,
    error_message: str | None,
    started_at: float,
) -> ExecuteResponse:
    execution_time_ms = (time.perf_counter() - started_at) * 1000
    tool_execution.execution_time_ms = execution_time_ms
    db.add(tool_execution)

    await get_audit_logger().log(
        db,
        correlation_id=correlation_id,
        user_id=None,
        session_id=uuid.UUID(session_id) if session_id else None,
        agent_id=agent.id,
        action=action_type,
        tool=tool,
        parameters=parameters,
        matched_rules=matched_rules,
        decision=decision,
        risk_score=risk_score,
        execution_time_ms=execution_time_ms,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()

    is_injection = any(v.get("rule_type") in INJECTION_RULE_TYPES for v in violations)
    await get_dashboard_updater().record_request(
        decision=decision,
        agent_id=str(agent.id),
        tool=tool,
        risk_score=risk_score,
        execution_time_ms=execution_time_ms,
        is_injection_attempt=is_injection,
        is_rate_limited=rate_limited,
        matched_rule_count=len(matched_rules),
    )

    waf_requests_total.labels(decision=decision).inc()
    waf_risk_score.observe(risk_score)
    waf_request_duration_seconds.observe(execution_time_ms / 1000)
    for v in violations:
        waf_rule_violations_total.labels(rule_type=v.get("rule_type", "unknown")).inc()
    if rate_limited:
        waf_rate_limit_exceeded_total.inc()

    log_entry = {
        "correlation_id": correlation_id,
        "agent": agent.name,
        "tool": tool,
        "action_type": action_type,
        "decision": decision,
        "risk_score": risk_score,
        "status": status,
    }
    await broadcast_log_entry(log_entry)
    if decision == "block" or risk_category == "high":
        await broadcast_alert(
            {
                "severity": "critical" if decision == "block" else "warning",
                "title": f"{decision.upper()} — {tool}",
                "message": f"Agent '{agent.name}' action '{action_type}' on '{tool}' scored {risk_score} ({risk_category}).",
                "source": "decision_engine",
                "correlation_id": correlation_id,
            }
        )

    message = None
    if status == ToolExecutionStatus.BLOCKED.value:
        message = "Request blocked by Agent WAF policy engine."
    elif status == ToolExecutionStatus.AWAITING_CONFIRMATION.value:
        message = "Request requires human confirmation before execution."

    return ExecuteResponse(
        correlation_id=correlation_id,
        decision=decision,
        risk_score=risk_score,
        risk_category=risk_category,
        matched_rules=matched_rules,
        status=status,
        result=result,
        message=message,
        execution_time_ms=execution_time_ms,
    )


async def run_waf_pipeline(
    payload: ExecuteRequest,
    request: Request,
    db: AsyncSession,
    agent: Agent,
) -> ExecuteResponse:
    started_at = time.perf_counter()
    correlation_id = payload.correlation_id or uuid.uuid4().hex
    session_id = str(payload.session_id) if payload.session_id else None
    redis = get_redis()

    ctx = RuleEvalContext(
        agent_id=str(agent.id),
        user_id=None,
        session_id=session_id,
        department=agent.department,
        tool=payload.tool,
        action_type=payload.action_type.value,
        parameters=payload.parameters,
        correlation_id=correlation_id,
    )
    rule_result = await get_rule_engine().evaluate(db, redis, ctx)

    permission_allowed, permission_reason = await check_agent_permission(
        db, str(agent.id), payload.tool, payload.action_type.value
    )

    risk_factors = RiskFactors(
        action_type=payload.action_type.value,
        tool_allowed=rule_result.tool_allowed,
        violations=rule_result.violations,
        agent_trust_score=agent.trust_score,
    )
    risk_score, risk_category = get_risk_engine().calculate(risk_factors)

    decision_output = get_decision_engine().decide(
        DecisionInput(
            risk_score=risk_score,
            risk_category=risk_category,
            permission_allowed=permission_allowed,
            permission_reason=permission_reason,
            rule_eval=rule_result,
        )
    )

    result = None
    error_message = None
    if decision_output.decision == "allow":
        status = ToolExecutionStatus.EXECUTED.value
        tool_result = await execute_tool(payload.tool, payload.action_type.value, payload.parameters)
        if not tool_result.success:
            status = ToolExecutionStatus.FAILED.value
            error_message = tool_result.error
        result = tool_result.data
    elif decision_output.decision == "confirm":
        status = ToolExecutionStatus.AWAITING_CONFIRMATION.value
    else:
        status = ToolExecutionStatus.BLOCKED.value
        error_message = decision_output.reason

    tool_execution = ToolExecution(
        correlation_id=correlation_id,
        agent_id=agent.id,
        user_id=None,
        session_id=uuid.UUID(session_id) if session_id else None,
        tool_name=payload.tool,
        action_type=payload.action_type.value,
        parameters=payload.parameters,
        status=status,
        risk_score=risk_score,
        result=result,
        error_message=error_message,
    )

    return await _finalize(
        db,
        request,
        tool_execution=tool_execution,
        agent=agent,
        session_id=session_id,
        tool=payload.tool,
        action_type=payload.action_type.value,
        parameters=payload.parameters,
        correlation_id=correlation_id,
        matched_rules=rule_result.matched_rule_names,
        violations=rule_result.violations,
        rate_limited=rule_result.rate_limited,
        decision=decision_output.decision,
        risk_score=risk_score,
        risk_category=risk_category,
        status=status,
        result=result,
        error_message=error_message,
        started_at=started_at,
    )


@router.post("/execute", response_model=ExecuteResponse)
async def execute(
    payload: ExecuteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
) -> ExecuteResponse:
    return await run_waf_pipeline(payload, request, db, agent)


@router.post("/execute/confirm", response_model=ExecuteResponse)
async def confirm_execution(
    payload: ConfirmationRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
) -> ExecuteResponse:
    started_at = time.perf_counter()
    result_row = await db.execute(
        select(ToolExecution).where(ToolExecution.correlation_id == payload.correlation_id)
    )
    tool_execution = result_row.scalar_one_or_none()
    if tool_execution is None or tool_execution.status != ToolExecutionStatus.AWAITING_CONFIRMATION.value:
        return ExecuteResponse(
            correlation_id=payload.correlation_id,
            decision="block",
            risk_score=0,
            risk_category="low",
            matched_rules=[],
            status="failed",
            result=None,
            message="No pending confirmation found for this correlation id.",
            execution_time_ms=0.0,
        )

    result = None
    error_message = None
    if payload.approved:
        tool_result = await execute_tool(
            tool_execution.tool_name, tool_execution.action_type, tool_execution.parameters
        )
        decision = "allow"
        status = ToolExecutionStatus.EXECUTED.value if tool_result.success else ToolExecutionStatus.FAILED.value
        result = tool_result.data
        error_message = tool_result.error
    else:
        decision = "block"
        status = ToolExecutionStatus.BLOCKED.value
        error_message = "Rejected by approver."

    tool_execution.status = status
    tool_execution.result = result
    tool_execution.error_message = error_message

    return await _finalize(
        db,
        request,
        tool_execution=tool_execution,
        agent=agent,
        session_id=str(tool_execution.session_id) if tool_execution.session_id else None,
        tool=tool_execution.tool_name,
        action_type=tool_execution.action_type,
        parameters=tool_execution.parameters,
        correlation_id=tool_execution.correlation_id,
        matched_rules=[],
        violations=[],
        rate_limited=False,
        decision=decision,
        risk_score=tool_execution.risk_score,
        risk_category="medium",
        status=status,
        result=result,
        error_message=error_message,
        started_at=started_at,
    )

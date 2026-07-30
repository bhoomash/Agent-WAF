from datetime import datetime
from uuid import UUID

from app.schemas.common import ORMBase


class AuditLogResponse(ORMBase):
    id: UUID
    timestamp: datetime
    correlation_id: str
    user_id: UUID | None
    session_id: UUID | None
    agent_id: UUID | None
    action: str
    tool: str
    parameters: dict
    matched_rules: list
    decision: str
    risk_score: int
    execution_time_ms: float | None
    ip_address: str | None
    user_agent: str | None


class ToolExecutionResponse(ORMBase):
    id: UUID
    timestamp: datetime
    correlation_id: str
    agent_id: UUID | None
    tool_name: str
    action_type: str
    status: str
    risk_score: int
    execution_time_ms: float | None


class ViolationResponse(ORMBase):
    id: UUID
    created_at: datetime
    rule_name: str
    rule_type: str
    severity: str
    agent_id: UUID | None
    details: dict
    correlation_id: str | None

from uuid import UUID

from pydantic import BaseModel, Field

from app.database.models.enums import ActionType


class ExecuteRequest(BaseModel):
    agent_id: UUID
    session_id: UUID | None = None
    tool: str = Field(min_length=1, max_length=100)
    action_type: ActionType
    parameters: dict = Field(default_factory=dict)
    correlation_id: str | None = None


class ExecuteResponse(BaseModel):
    correlation_id: str
    decision: str
    risk_score: int
    risk_category: str
    matched_rules: list[str]
    status: str
    result: dict | None = None
    message: str | None = None
    execution_time_ms: float


class ConfirmationRequest(BaseModel):
    correlation_id: str
    approved: bool
    approver_id: UUID | None = None

from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import TimestampedORM


class AgentResponse(TimestampedORM):
    name: str
    description: str | None
    department: str | None
    status: str
    trust_score: int


class AgentPermissionCreate(BaseModel):
    agent_id: UUID
    tool_name: str
    allowed_actions: list[str]
    scope: dict = {}
    is_allowed: bool = True


class AgentPermissionResponse(TimestampedORM):
    agent_id: UUID
    tool_name: str
    allowed_actions: list[str]
    scope: dict
    is_allowed: bool

from pydantic import BaseModel, Field

from app.schemas.common import TimestampedORM


class PolicyCreate(BaseModel):
    name: str
    description: str | None = None
    definition: dict = Field(default_factory=dict)
    is_active: bool = True


class PolicyResponse(TimestampedORM):
    name: str
    description: str | None
    version: int
    is_active: bool
    definition: dict
    created_by: str | None


class RuleResponse(TimestampedORM):
    name: str
    rule_type: str
    description: str | None
    severity: str
    is_active: bool
    config: dict
    risk_weight: int


class RulesReloadResponse(BaseModel):
    reloaded: bool
    rule_count: int
    version_hash: str

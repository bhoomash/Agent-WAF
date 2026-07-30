from pydantic import BaseModel


class DashboardSummary(BaseModel):
    total_requests: int
    allowed: int
    blocked: int
    confirmations_required: int
    threats_detected: int
    rate_limit_violations: int
    injection_attempts: int
    average_response_time_ms: float
    active_sessions: int
    policy_hits: int


class TopItem(BaseModel):
    key: str
    count: int


class DashboardResponse(BaseModel):
    summary: DashboardSummary
    top_agents: list[TopItem]
    top_tools: list[TopItem]
    top_violations: list[TopItem]
    requests_timeseries: list[dict]


class HealthResponse(BaseModel):
    status: str
    database: str
    redis: str
    llm: str
    version: str
    build: str
    uptime_seconds: float

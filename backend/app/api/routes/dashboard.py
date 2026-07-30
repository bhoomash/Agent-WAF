import time
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import get_settings
from app.database.models.audit import AuditLog, ToolExecution
from app.database.models.session import Session as SessionModel
from app.database.models.violation import RuleViolation
from app.database.redis_client import get_redis
from app.database.session import engine, get_db
from app.logger.audit.dashboard_updater import get_dashboard_updater
from app.monitoring.health.health_checker import get_health
from app.monitoring.metrics.prometheus_metrics import get_metrics_response
from app.schemas.audit import AuditLogResponse, ToolExecutionResponse, ViolationResponse
from app.schemas.dashboard import DashboardResponse, DashboardSummary, HealthResponse, TopItem

router = APIRouter()

settings = get_settings()

# Approximate process start time, used to compute uptime_seconds for /health.
_START_TIME = time.monotonic()


class SessionSummary(BaseModel):
    id: UUID
    user_id: UUID
    ip_address: str | None
    expires_at: datetime


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(db: AsyncSession = Depends(get_db)) -> DashboardResponse:
    updater = get_dashboard_updater()

    summary = await updater.get_summary()
    top_agents = await updater.get_top("top_agents")
    top_tools = await updater.get_top("top_tools")
    timeseries = await updater.get_timeseries()

    violation_result = await db.execute(
        select(RuleViolation.rule_type, func.count(RuleViolation.id).label("count"))
        .group_by(RuleViolation.rule_type)
        .order_by(func.count(RuleViolation.id).desc())
        .limit(10)
    )
    top_violations = [TopItem(key=rule_type, count=count) for rule_type, count in violation_result.all()]

    return DashboardResponse(
        summary=DashboardSummary(**summary),
        top_agents=[TopItem(key=key, count=count) for key, count in top_agents],
        top_tools=[TopItem(key=key, count=count) for key, count in top_tools],
        top_violations=top_violations,
        requests_timeseries=timeseries,
    )


@router.get("/metrics")
async def get_metrics() -> Response:
    return get_metrics_response()


@router.get("/health", response_model=HealthResponse)
async def get_health_status() -> HealthResponse:
    return await get_health(engine, get_redis(), settings, _START_TIME)


@router.get("/liveness")
async def get_liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/readiness", response_model=HealthResponse)
async def get_readiness() -> HealthResponse:
    health = await get_health(engine, get_redis(), settings, _START_TIME)
    if health.status != "healthy":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=health.model_dump())
    return health


@router.get("/audit", response_model=list[AuditLogResponse])
async def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    agent_id: UUID | None = Query(default=None),
    decision: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLog]:
    query = select(AuditLog)
    if agent_id is not None:
        query = query.where(AuditLog.agent_id == agent_id)
    if decision is not None:
        query = query.where(AuditLog.decision == decision)

    query = query.order_by(AuditLog.timestamp.desc()).offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    return list(result.scalars().all())


@router.get("/violations", response_model=list[ViolationResponse])
async def list_violations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[RuleViolation]:
    query = (
        select(RuleViolation)
        .order_by(RuleViolation.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(query)
    return list(result.scalars().all())


@router.get("/logs", response_model=list[ToolExecutionResponse])
async def list_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[ToolExecution]:
    query = (
        select(ToolExecution)
        .order_by(ToolExecution.timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(query)
    return list(result.scalars().all())


@router.get("/sessions", response_model=list[SessionSummary])
async def list_sessions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[SessionModel]:
    now = datetime.now(timezone.utc)
    query = (
        select(SessionModel)
        .where(SessionModel.revoked.is_(False), SessionModel.expires_at > now)
        .order_by(SessionModel.expires_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(query)
    return list(result.scalars().all())

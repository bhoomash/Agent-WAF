import logging
import sys
import uuid
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.audit import AuditLog


def configure_logging(settings: Any) -> None:
    """Configure structlog (and stdlib logging) to emit JSON lines with
    timestamp/level/logger/event fields, honoring settings.LOG_LEVEL.

    Call this once at application startup.
    """
    log_level = getattr(logging, str(settings.LOG_LEVEL).upper(), logging.INFO)

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
    )

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    renderer: Any
    if getattr(settings, "LOG_JSON", True):
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    for handler in root_logger.handlers:
        handler.setFormatter(formatter)


class AuditLogger:
    """Persists audit trail entries to Postgres and emits a structured
    JSON log line for every decision made by the WAF.
    """

    def __init__(self) -> None:
        self._log = structlog.get_logger("audit")

    async def log(
        self,
        db: AsyncSession,
        *,
        correlation_id: str,
        user_id: uuid.UUID | None,
        session_id: uuid.UUID | None,
        agent_id: uuid.UUID | None,
        action: str,
        tool: str,
        parameters: dict,
        matched_rules: list[str],
        decision: str,
        risk_score: int,
        execution_time_ms: float,
        ip_address: str | None,
        user_agent: str | None,
    ) -> AuditLog:
        audit_log = AuditLog(
            correlation_id=correlation_id,
            user_id=user_id,
            session_id=session_id,
            agent_id=agent_id,
            action=action,
            tool=tool,
            parameters=parameters,
            matched_rules=matched_rules,
            decision=decision,
            risk_score=risk_score,
            execution_time_ms=execution_time_ms,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(audit_log)
        await db.commit()
        await db.refresh(audit_log)

        self._log.info(
            "audit_event",
            correlation_id=correlation_id,
            user_id=str(user_id) if user_id else None,
            session_id=str(session_id) if session_id else None,
            agent_id=str(agent_id) if agent_id else None,
            action=action,
            tool=tool,
            parameters=parameters,
            matched_rules=matched_rules,
            decision=decision,
            risk_score=risk_score,
            execution_time_ms=execution_time_ms,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        return audit_log


_audit_logger: AuditLogger | None = None


def get_audit_logger() -> AuditLogger:
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger

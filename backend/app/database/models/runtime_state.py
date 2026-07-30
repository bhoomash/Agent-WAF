import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.database.session import Base


class RateLimit(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Durable audit trail of rate-limit windows; live counters are kept in Redis."""

    __tablename__ = "rate_limits"

    scope_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # agent|user|session|api
    scope_key: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    limit_value: Mapped[int] = mapped_column(Integer, nullable=False)
    exceeded: Mapped[bool] = mapped_column(default=False, nullable=False)


class SequenceState(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "sequence_states"

    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    sequence_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    current_step: Mapped[str] = mapped_column(String(100), nullable=False)
    completed_steps: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    is_complete: Mapped[bool] = mapped_column(default=False, nullable=False)

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.database.session import Base


class ToolPermission(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tool_permissions"

    tool_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    action_type: Mapped[str] = mapped_column(String(20), nullable=False)
    is_allowed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_rows: Mapped[int] = mapped_column(Integer, nullable=True)
    max_payload_bytes: Mapped[int] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(String(500), nullable=True)


class AgentPermission(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "agent_permissions"

    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    allowed_actions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    scope: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    is_allowed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    agent: Mapped["Agent"] = relationship(back_populates="permissions")

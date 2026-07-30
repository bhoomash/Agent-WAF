from datetime import datetime

from sqlalchemy import DateTime, Float, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.mixins import UUIDPrimaryKeyMixin
from app.database.session import Base


class DashboardMetric(Base, UUIDPrimaryKeyMixin):
    """Time-series rollup snapshots for historical dashboard charts (live counters live in Redis)."""

    __tablename__ = "dashboard_metrics"

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    dimensions: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

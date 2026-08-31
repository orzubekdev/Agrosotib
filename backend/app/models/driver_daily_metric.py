import uuid
from datetime import date as date_
from datetime import datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class DriverDailyMetric(Base, UUIDMixin):
    """One row per (driver, day) — written by `daily_entity_metrics_worker`
    (spec §13-16). Distinct from the platform-wide `DailyAnalytics` (Phase
    11) — this is the per-driver breakdown that table never had."""

    __tablename__ = "driver_daily_metrics"
    __table_args__ = (UniqueConstraint("driver_id", "date", name="uq_driver_daily_metrics"),)

    driver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("driver_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    date: Mapped[date_] = mapped_column(Date, nullable=False, index=True)
    total_jobs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_jobs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancelled_jobs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    acceptance_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    completion_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    earnings: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    distance_km: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    online_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

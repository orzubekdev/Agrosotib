import uuid
from datetime import date as date_
from datetime import datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class RegionDailyMetric(Base, UUIDMixin):
    """One row per (region, day) (spec §25-26). `region_id` is always set —
    addresses that don't resolve to a named region are bucketed under the
    seeded "Noma'lum" (UNKNOWN) region row rather than a nullable column,
    so the unique constraint below doesn't have to special-case NULL."""

    __tablename__ = "region_daily_metrics"
    __table_args__ = (UniqueConstraint("region_id", "date", name="uq_region_daily_metrics"),)

    region_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("regions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date_] = mapped_column(Date, nullable=False, index=True)
    orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gmv: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    revenue: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    drivers_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    farmers_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deliveries_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

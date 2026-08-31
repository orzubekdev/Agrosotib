from datetime import date as date_
from datetime import datetime

from sqlalchemy import Date, DateTime, Integer, SmallInteger, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class HourlyMetric(Base, UUIDMixin):
    """One row per (date, hour) in platform-local (Asia/Tashkent) time
    (spec §79) — feeds peak-hours analytics (spec §37)."""

    __tablename__ = "hourly_metrics"
    __table_args__ = (UniqueConstraint("date", "hour", name="uq_hourly_metrics"),)

    date: Mapped[date_] = mapped_column(Date, nullable=False, index=True)
    hour: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivery_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_drivers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_deliveries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

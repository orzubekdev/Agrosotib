from datetime import date as date_
from datetime import datetime

from sqlalchemy import Date, DateTime, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base


class DailyAnalytics(Base):
    """One pre-aggregated row per calendar day (spec §69-70) — written once
    a day by `jobs.daily_analytics_job`. PostgreSQL aggregation is the whole
    MVP architecture (spec §69 explicitly defers ClickHouse/BigQuery/a real
    warehouse); every `AnalyticsService` chart/metric that needs history
    beyond a live query window reads this table instead of re-scanning
    `orders`/`financial_transactions` from scratch. `date` is the PK — the
    job is idempotent (upsert), safe to re-run for the same day."""

    __tablename__ = "daily_analytics"

    date: Mapped[date_] = mapped_column(Date, primary_key=True)
    total_orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancelled_orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gmv: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    revenue: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    new_users: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_farmers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_buyers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_drivers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_deliveries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    refunds_total: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

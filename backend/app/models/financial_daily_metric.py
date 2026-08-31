from datetime import date as date_
from datetime import datetime

from sqlalchemy import Boolean, Date, DateTime, Numeric
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base


class FinancialDailyMetric(Base):
    """Ledger-derived daily GMV/revenue (spec §50-52) — deliberately a
    SEPARATE table from the order-derived `DailyAnalytics` (Phase 11)
    rather than a shared/extended one, precisely so the two can be
    diffed. `FinancialReconciliationService` writes both `*_ledger`
    figures here and `reconciliation_diff`/`reconciled` after comparing
    against `DailyAnalytics` for the same date; a `reconciled=false` row
    is what a RECONCILIATION_ERROR alert is raised from (spec §52,
    invariant list in docs/business-logic.md §18)."""

    __tablename__ = "financial_daily_metrics"

    date: Mapped[date_] = mapped_column(Date, primary_key=True)
    gmv: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    revenue: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    commission: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    delivery_revenue: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    refunds: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    driver_payouts: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    farmer_payouts: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    net_revenue: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    # Order-derived GMV/revenue (DailyAnalytics) minus this row's ledger
    # figures — 0 if they reconcile exactly.
    reconciliation_diff: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False, default=0)
    reconciled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

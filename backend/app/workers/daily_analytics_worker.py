"""`jobs.daily_analytics_job` (Phase 11 spec §70) — computes and upserts
yesterday's `daily_analytics` row. Runs once a day; idempotent (upsert by
`date` PK), safe to re-run for the same day."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.models.daily_analytics import DailyAnalytics
from app.models.enums import UserRole
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.user_repository import UserRepository


def run_daily_analytics(db: Session, *, for_date: date | None = None) -> DailyAnalytics:
    target = for_date or (datetime.now(UTC).date() - timedelta(days=1))

    analytics = AnalyticsRepository(db)
    users = UserRepository(db)

    daily = analytics.daily_order_stats(target, target).get(
        target, {"orders": 0, "completed": 0, "cancelled": 0, "gmv": 0.0}
    )
    refunds = analytics.refund_total(target, target)
    new_users = users.count_new_since(target)
    new_farmers = users.count_new_since(target, role=UserRole.SELLER)
    new_buyers = users.count_new_since(target, role=UserRole.BUYER)
    new_drivers = users.count_new_since(target, role=UserRole.DRIVER)
    completed_deliveries = analytics.driver_completed_deliveries(target, target)
    revenue = analytics.platform_revenue(target, target)

    row = db.get(DailyAnalytics, target)
    if row is None:
        row = DailyAnalytics(date=target)
        db.add(row)

    row.total_orders = daily["orders"]
    row.completed_orders = daily["completed"]
    row.cancelled_orders = daily["cancelled"]
    row.gmv = daily["gmv"] - float(refunds)
    row.revenue = float(revenue)
    row.new_users = new_users
    row.new_farmers = new_farmers
    row.new_buyers = new_buyers
    row.new_drivers = new_drivers
    row.completed_deliveries = completed_deliveries
    row.refunds_total = float(refunds)

    db.commit()
    return row

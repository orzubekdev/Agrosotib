"""`jobs.hourly_metrics` (spec §79, §81) — upserts the just-completed
Tashkent-local hour's row. Runs hourly; `available_drivers` is a live
snapshot at run time (there's no historical per-hour driver-status log to
derive it from retroactively), everything else is a real count for that
hour window."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.driver import DriverProfile
from app.models.enums import DeliveryRequestStatus, DriverStatus
from app.models.hourly_metric import HourlyMetric
from app.repositories.analytics_repository import AnalyticsRepository
from app.utils.timezone import tashkent_now


def run_hourly_metrics(db: Session) -> HourlyMetric:
    now = tashkent_now() - timedelta(hours=1)
    target_date = now.date()
    target_hour = now.hour

    analytics = AnalyticsRepository(db)
    daily = analytics.daily_order_stats(target_date, target_date).get(target_date, {"orders": 0})
    outcomes = analytics.delivery_outcome_counts(target_date, target_date)
    completed_deliveries = outcomes.get(DeliveryRequestStatus.DELIVERED.value, 0)
    available_drivers_count = (
        db.scalar(select(func.count()).where(DriverProfile.status == DriverStatus.AVAILABLE)) or 0
    )

    stmt = select(HourlyMetric).where(
        HourlyMetric.date == target_date, HourlyMetric.hour == target_hour
    )
    row = db.scalar(stmt)
    if row is None:
        row = HourlyMetric(date=target_date, hour=target_hour)
        db.add(row)

    row.orders = daily["orders"]
    row.delivery_requests = daily["orders"]
    row.available_drivers = available_drivers_count
    row.completed_deliveries = completed_deliveries

    db.commit()
    return row

"""`jobs.daily_entity_metrics` (spec §80) — the per-driver/farmer/buyer/
product/region daily rollups (`docs/database.md` §18), computed and upserted
for the previous Tashkent-local calendar day. Distinct from
`daily_analytics_worker` (Phase 11, platform-wide, still UTC-day bucketed) —
this is new-this-phase, per-entity, and Tashkent-local by design (spec §94,
critical test §105)."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.buyer_daily_metric import BuyerDailyMetric
from app.models.driver_daily_metric import DriverDailyMetric
from app.models.farmer_daily_metric import FarmerDailyMetric
from app.models.product_daily_metric import ProductDailyMetric
from app.models.region_daily_metric import RegionDailyMetric
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.driver_session_repository import DriverSessionRepository
from app.utils.timezone import tashkent_day_bounds, tashkent_today


def run_daily_entity_metrics(db: Session, *, for_date: date | None = None) -> int:
    target = for_date or (tashkent_today() - timedelta(days=1))
    day_start, day_end = tashkent_day_bounds(target)

    analytics = AnalyticsRepository(db)
    sessions = DriverSessionRepository(db)
    drivers = DriverProfileRepository(db)
    rows_written = 0

    for driver_id, stats in analytics.all_driver_daily_stats(target, target):
        driver = drivers.get(driver_id)
        online_seconds = sessions.total_online_seconds(driver_id, day_start, day_end)
        row = _get_or_create(db, DriverDailyMetric, driver_id=driver_id, date=target)
        row.total_jobs = stats["total_jobs"]
        row.completed_jobs = stats["completed_jobs"]
        row.cancelled_jobs = stats["cancelled_jobs"]
        row.earnings = stats["earnings"]
        row.distance_km = stats["distance_km"]
        row.online_seconds = int(online_seconds)
        row.acceptance_rate = float(driver.acceptance_rate) if driver else 0.0
        row.completion_rate = (
            round(stats["completed_jobs"] / stats["total_jobs"] * 100, 2)
            if stats["total_jobs"]
            else 0.0
        )
        rows_written += 1

    for farmer_id, orders, cancelled, units, revenue in analytics.all_farmer_daily_stats(
        target, target
    ):
        row = _get_or_create(db, FarmerDailyMetric, farmer_id=farmer_id, date=target)
        row.orders = orders
        row.cancelled_orders = cancelled
        row.units_sold = units
        row.revenue = revenue
        rows_written += 1

    for buyer_id, orders, cancelled, spending in analytics.all_buyer_daily_stats(target, target):
        row = _get_or_create(db, BuyerDailyMetric, buyer_id=buyer_id, date=target)
        row.orders = orders
        row.cancelled_orders = cancelled
        row.spending = spending
        rows_written += 1

    for pid, views, orders, units, revenue, cancellations in analytics.all_product_daily_stats(
        target, target
    ):
        row = _get_or_create(db, ProductDailyMetric, product_id=pid, date=target)
        row.views = views
        row.orders = orders
        row.units_sold = units
        row.revenue = revenue
        row.cancellations = cancellations
        rows_written += 1

    for (
        region_id,
        _name,
        orders,
        gmv,
        revenue,
        deliveries,
        farmers,
        drivers_count,
    ) in analytics.region_breakdown(target, target):
        row = _get_or_create(db, RegionDailyMetric, region_id=region_id, date=target)
        row.orders = orders
        row.gmv = gmv
        row.revenue = revenue
        row.deliveries_count = deliveries
        row.farmers_count = farmers
        row.drivers_count = drivers_count
        rows_written += 1

    db.commit()
    return rows_written


def _get_or_create(db: Session, model, **keys):
    stmt = select(model)
    for k, v in keys.items():
        stmt = stmt.where(getattr(model, k) == v)
    row = db.scalar(stmt)
    if row is None:
        row = model(**keys)
        db.add(row)
        db.flush()
    return row

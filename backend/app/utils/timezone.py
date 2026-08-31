"""Platform-local (Asia/Tashkent) date helpers for analytics day-bucketing
(spec §94, critical test §105). Every timestamp is still stored in UTC
(`DateTime(timezone=True)` everywhere, unchanged) — only *bucketing into a
calendar day* (dashboard "Today"/"Yesterday" filters, the new per-entity
daily-metric workers, `HourlyMetric`'s hour-of-day) uses this module instead
of UTC's own calendar day. Pre-existing Phase 11 aggregation
(`daily_analytics_worker`, `DriverEarningsService`'s old day boundary) is
left on its established UTC-day convention rather than silently reinterpreted
— see docs/database.md §18 for why that's a deliberate, documented,
low-blast-radius non-change."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings

TASHKENT_TZ = ZoneInfo(get_settings().platform_timezone)


def tashkent_now() -> datetime:
    return datetime.now(UTC).astimezone(TASHKENT_TZ)


def tashkent_today() -> date:
    return tashkent_now().date()


def tashkent_day_bounds(day: date) -> tuple[datetime, datetime]:
    """UTC-aware [start, end) bounds of `day` as measured in Tashkent local
    time — the correct way to query `WHERE created_at >= start AND
    created_at < end` against a UTC-stored timestamp column so a row
    created at 23:59 Tashkent time (18:59 UTC) still lands on the right
    calendar day."""
    start_local = datetime(day.year, day.month, day.day, tzinfo=TASHKENT_TZ)
    end_local = datetime(day.year, day.month, day.day, 23, 59, 59, 999999, tzinfo=TASHKENT_TZ)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def to_tashkent_date(dt: datetime) -> date:
    """Which Tashkent-local calendar day a (timezone-aware) timestamp falls
    on."""
    return dt.astimezone(TASHKENT_TZ).date()

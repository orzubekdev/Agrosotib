"""Location breadcrumb retention (Phase 9 spec §19, §60) — prunes both the
Phase 8 driver-wide `driver_locations` table (via `LocationService`, used by
the matching/idle-time score) and this phase's per-delivery
`driver_location_history` table, using the same `LOCATION_HISTORY_RETENTION_
DAYS` window for both.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories.driver_repository import DriverLocationHistoryRepository
from app.services.location_service import LocationService


def run_cleanup(db: Session, redis_client, *, retention_days: int | None = None) -> int:
    settings = get_settings()
    days = (
        retention_days if retention_days is not None else settings.location_history_retention_days
    )
    deleted = LocationService(db, redis_client).cleanup_old_breadcrumbs(retention_days=days)
    cutoff = datetime.now(UTC) - timedelta(days=days)
    deleted += DriverLocationHistoryRepository(db).delete_older_than(cutoff)
    return deleted

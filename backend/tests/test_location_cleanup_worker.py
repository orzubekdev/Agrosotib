"""`workers/location_cleanup_worker.py` — prunes both breadcrumb tables
(Phase 9 spec §19). DB + fake Redis required (LocationService touches both)."""

from datetime import UTC, datetime, timedelta

from app.repositories.driver_repository import DriverLocationRepository
from app.workers.location_cleanup_worker import run_cleanup
from tests.factories import make_available_driver, make_driver_location_history


def test_run_cleanup_prunes_both_tables(db, fake_redis):
    driver = make_available_driver(db)
    make_driver_location_history(db, driver, recorded_at=datetime.now(UTC) - timedelta(days=40))
    DriverLocationRepository(db).record(driver.id, lat=41.31, lng=69.24, speed=None, heading=None)
    old_driver_location = DriverLocationRepository(db).record(
        driver.id, lat=41.31, lng=69.24, speed=None, heading=None
    )
    old_driver_location.recorded_at = datetime.now(UTC) - timedelta(days=40)
    db.commit()

    deleted = run_cleanup(db, fake_redis, retention_days=30)

    assert deleted >= 2

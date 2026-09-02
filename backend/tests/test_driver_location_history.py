"""Per-delivery location breadcrumb repository (Phase 9 spec §15-19, test
#12 driver location event, test #19 retention indirectly). DB required."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.repositories.driver_repository import DriverLocationHistoryRepository
from tests.factories import make_available_driver, make_driver_location_history

# Phase 25: this whole file exercises driver location tracking, so it opts
# into DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def test_record_stores_a_breadcrumb(db):
    driver = make_available_driver(db)
    repo = DriverLocationHistoryRepository(db)

    entry = repo.record(driver.id, delivery_id=None, lat=41.31, lng=69.24, speed=40.0, heading=90.0)

    assert entry.latitude == 41.31
    assert entry.speed == 40.0


def test_list_for_delivery_orders_by_recorded_at(db):
    driver = make_available_driver(db)
    older = make_driver_location_history(
        db, driver, recorded_at=datetime.now(UTC) - timedelta(minutes=5)
    )
    newer = make_driver_location_history(db, driver, delivery_id=None)
    # give both the same delivery_id to test filtering
    delivery_id = uuid.uuid4()
    older.delivery_id = delivery_id
    newer.delivery_id = delivery_id
    db.flush()

    entries = DriverLocationHistoryRepository(db).list_for_delivery(delivery_id)
    assert [e.id for e in entries] == [older.id, newer.id]


def test_delete_older_than_prunes_old_rows_only(db):
    driver = make_available_driver(db)
    old = make_driver_location_history(
        db, driver, recorded_at=datetime.now(UTC) - timedelta(days=40)
    )
    recent = make_driver_location_history(db, driver)
    db.commit()

    cutoff = datetime.now(UTC) - timedelta(days=30)
    deleted = DriverLocationHistoryRepository(db).delete_older_than(cutoff)

    assert deleted == 1
    assert db.get(type(old), old.id) is None
    assert db.get(type(recent), recent.id) is not None

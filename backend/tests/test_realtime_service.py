"""Admin realtime dashboard aggregation + SLA breach detection (Phase 9 spec
§48-51, test #27 SLA warning, test #30 admin realtime access). DB required."""

from datetime import UTC, datetime, timedelta

from app.models.enums import DeliveryRequestStatus, DriverStatus
from app.services.realtime_service import RealtimeService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_farmer,
    make_order,
)


def test_admin_summary_counts_reflect_current_state(db):
    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    driver_b.status = DriverStatus.BUSY
    db.commit()

    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    make_delivery_request(db, order, status=DeliveryRequestStatus.SEARCHING)
    db.commit()

    summary = RealtimeService(db).admin_summary()

    assert summary.drivers_online == 2  # AVAILABLE + BUSY both "online"
    assert summary.drivers_busy == 1
    assert summary.searching_deliveries >= 1
    assert summary.active_deliveries >= 1
    assert driver_a.status == DriverStatus.AVAILABLE  # sanity, unrelated fixture didn't mutate it


def test_check_sla_breaches_flags_stale_assigned_delivery(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    # Simulate "assigned a long time ago" by back-dating updated_at directly.
    delivery_request.updated_at = datetime.now(UTC) - timedelta(hours=2)
    db.commit()

    breached = RealtimeService(db).check_sla_breaches()

    assert delivery_request.id in {d.id for d in breached}


def test_check_sla_breaches_ignores_fresh_assignment(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    db.commit()

    breached = RealtimeService(db).check_sla_breaches()

    assert delivery_request.id not in {d.id for d in breached}

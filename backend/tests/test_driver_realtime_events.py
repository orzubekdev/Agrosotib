"""Driver-facing realtime events flow through the outbox too (Phase 9 spec
§42-44, tests #11 driver offer event, #22 offer expiration). DB required."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models.enums import DeliveryRequestStatus, OrderStatus
from app.models.outbox_event import OutboxEvent
from app.repositories.delivery_repository import DriverOfferRepository
from app.services.driver_matching_service import DriverMatchingService
from app.services.driver_offer_service import DriverOfferService
from app.services.event_service import EventService
from app.services.order_status_service import OrderStatusService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_offer,
    make_farmer,
    make_order,
    set_driver_location,
)

# Phase 25: this whole file exercises driver dispatch/outbox events, so it
# opts into DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def _outbox_events_for(db, *, aggregate_id, event_type=None):
    stmt = select(OutboxEvent).where(OutboxEvent.aggregate_id == aggregate_id)
    if event_type is not None:
        stmt = stmt.where(OutboxEvent.event_type == event_type)
    return list(db.scalars(stmt))


def test_matching_creates_new_driver_offer_outbox_event(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    set_driver_location(db, driver, lat=41.3111, lng=69.2406)

    DriverMatchingService(db).find_and_offer(delivery_request)

    events = _outbox_events_for(db, aggregate_id=driver.id, event_type="NEW_DRIVER_OFFER")
    assert len(events) == 1


def test_accept_emits_offer_cancelled_for_other_drivers(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, cargo_weight_kg=Decimal("100"))
    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    offer_a = make_driver_offer(db, delivery_request, driver_a)
    make_driver_offer(db, delivery_request, driver_b)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
    ):
        OrderStatusService(db).transition(order, status, changed_by_user_id=None)

    DriverOfferService(db).accept(driver_a, offer_a.id)

    events = _outbox_events_for(db, aggregate_id=driver_b.id, event_type="OFFER_CANCELLED")
    assert len(events) == 1


def test_offer_expiration_emits_offer_expired_event(db):
    """Exercises the same expire_stale + emit_driver_event logic
    `jobs.offer_expiration_job` runs, against the test's own `db` fixture
    directly — the Celery-wrapped task opens its own `SessionLocal()`
    against DATABASE_URL, a different connection than this test's isolated
    TEST_DATABASE_URL transaction, so it's exercised at the repository/
    service level here instead (same approach as every other job test in
    this suite)."""
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(
        db, order, status=DeliveryRequestStatus.SEARCHING, cargo_weight_kg=Decimal("100")
    )
    driver = make_available_driver(db)
    stale = make_driver_offer(
        db, delivery_request, driver, sent_at=datetime.now(UTC) - timedelta(minutes=10)
    )
    db.commit()

    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(seconds=settings.driver_offer_timeout_seconds)
    expired = DriverOfferRepository(db).expire_stale(older_than=cutoff)
    events = EventService(db)
    for offer in expired:
        events.emit_driver_event(
            event_type="OFFER_EXPIRED",
            driver_id=offer.driver_id,
            payload={"offer_id": str(offer.id)},
        )
    db.commit()

    outbox_events = _outbox_events_for(db, aggregate_id=driver.id, event_type="OFFER_EXPIRED")
    assert len(outbox_events) == 1
    db.refresh(stale)
    assert stale.status.value == "EXPIRED"

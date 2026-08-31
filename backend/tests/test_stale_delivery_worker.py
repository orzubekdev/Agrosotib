"""release_stale_delivery_job (Phase 13 spec §67-68, §99) — a request stuck
SEARCHING past the stale window with attempts exhausted is marked FAILED and
the buyer is notified; the order itself is left untouched. DB required."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.config import get_settings
from app.models.enums import DeliveryRequestStatus, NotificationType, OrderStatus
from app.workers.stale_delivery_worker import release_stale_deliveries
from tests.factories import (
    make_address,
    make_buyer,
    make_delivery_request,
    make_farmer,
    make_order,
)


def _setup(db, **delivery_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    order.status = OrderStatus.DRIVER_SEARCHING
    db.commit()
    delivery_request = make_delivery_request(db, order, **delivery_kwargs)
    return buyer, order, delivery_request


def test_marks_exhausted_stale_search_as_failed(db):
    settings = get_settings()
    stale_time = datetime.now(UTC) - timedelta(minutes=settings.driver_search_stale_minutes + 5)
    buyer, order, delivery_request = _setup(
        db,
        cargo_weight_kg=Decimal("100"),
        search_attempts=settings.driver_search_max_attempts,
        created_at=stale_time,
    )

    released = release_stale_deliveries(db)

    assert any(d.id == delivery_request.id for d in released)
    db.refresh(delivery_request)
    assert delivery_request.status == DeliveryRequestStatus.FAILED
    # order status itself is left untouched — buyer chooses retry or cancel
    db.refresh(order)
    assert order.status == OrderStatus.DRIVER_SEARCHING


def test_does_not_touch_a_fresh_search(db):
    settings = get_settings()
    buyer, order, delivery_request = _setup(
        db,
        cargo_weight_kg=Decimal("100"),
        search_attempts=settings.driver_search_max_attempts,
    )

    released = release_stale_deliveries(db)

    assert all(d.id != delivery_request.id for d in released)
    db.refresh(delivery_request)
    assert delivery_request.status == DeliveryRequestStatus.SEARCHING


def test_does_not_touch_a_stale_search_with_few_attempts(db):
    settings = get_settings()
    stale_time = datetime.now(UTC) - timedelta(minutes=settings.driver_search_stale_minutes + 5)
    buyer, order, delivery_request = _setup(
        db, cargo_weight_kg=Decimal("100"), search_attempts=1, created_at=stale_time
    )

    released = release_stale_deliveries(db)

    assert all(d.id != delivery_request.id for d in released)


def test_notifies_the_buyer(db):
    settings = get_settings()
    stale_time = datetime.now(UTC) - timedelta(minutes=settings.driver_search_stale_minutes + 5)
    buyer, order, delivery_request = _setup(
        db,
        cargo_weight_kg=Decimal("100"),
        search_attempts=settings.driver_search_max_attempts,
        created_at=stale_time,
    )

    release_stale_deliveries(db)

    from app.repositories.notification_repository import NotificationRepository

    notifications, _total = NotificationRepository(db).list_for_user_paginated(
        buyer.user_id, page=1, page_size=20
    )
    assert any(n.type == NotificationType.NO_DRIVER_AVAILABLE for n in notifications)

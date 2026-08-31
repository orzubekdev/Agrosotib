"""Pickup confirmation code — generation on mark_ready, verification on
complete_pickup (Phase 12 spec §69-70). DB required."""

from decimal import Decimal

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    InvalidPickupCodeError,
    PickupCodeAttemptsExceededError,
    PickupCodeNotIssuedError,
)
from app.models.enums import DeliveryMethod, OrderStatus
from app.models.notification import Notification
from app.services.order_service import OrderService
from app.services.order_status_service import OrderStatusService
from tests.factories import make_address, make_buyer, make_farmer, make_order


def _preparing_pickup_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(
        db, buyer, farmer, pickup, delivery_method=DeliveryMethod.PICKUP, subtotal=Decimal("100000")
    )
    status_service = OrderStatusService(db)
    for status in (OrderStatus.CONFIRMED, OrderStatus.FARMER_ACCEPTED, OrderStatus.PREPARING):
        status_service.transition(order, status, changed_by_user_id=None)
    return order, farmer


def _latest_pickup_code(db, buyer_user_id) -> str:
    notification = (
        db.query(Notification)
        .filter(Notification.user_id == buyer_user_id, Notification.data.isnot(None))
        .order_by(Notification.created_at.desc())
        .first()
    )
    return notification.data["pickup_code"]


def test_mark_ready_issues_a_pickup_code(db):
    order, farmer = _preparing_pickup_order(db)
    OrderService(db).mark_ready(farmer, order.id)

    assert order.status == OrderStatus.READY_FOR_PICKUP
    assert order.pickup_code_hash is not None
    assert order.pickup_code_expires_at is not None
    assert order.pickup_code_attempts == 0


def test_correct_code_completes_the_order(db):
    order, farmer = _preparing_pickup_order(db)
    OrderService(db).mark_ready(farmer, order.id)
    code = _latest_pickup_code(db, order.buyer.user_id)

    OrderService(db).complete_pickup(farmer, order.id, pickup_code=code)

    assert order.status == OrderStatus.COMPLETED
    assert order.completed_at is not None


def test_wrong_code_is_rejected_and_counts_as_an_attempt(db):
    order, farmer = _preparing_pickup_order(db)
    OrderService(db).mark_ready(farmer, order.id)

    with pytest.raises(InvalidPickupCodeError):
        OrderService(db).complete_pickup(farmer, order.id, pickup_code="000000")

    assert order.pickup_code_attempts == 1
    assert order.status == OrderStatus.READY_FOR_PICKUP


def test_too_many_wrong_attempts_locks_out(db):
    order, farmer = _preparing_pickup_order(db)
    OrderService(db).mark_ready(farmer, order.id)
    settings = get_settings()

    for _ in range(settings.pickup_code_max_attempts):
        with pytest.raises(InvalidPickupCodeError):
            OrderService(db).complete_pickup(farmer, order.id, pickup_code="000000")

    with pytest.raises(PickupCodeAttemptsExceededError):
        OrderService(db).complete_pickup(farmer, order.id, pickup_code="000000")


def test_complete_pickup_before_ready_is_rejected(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, delivery_method=DeliveryMethod.PICKUP)

    with pytest.raises(PickupCodeNotIssuedError):
        OrderService(db).complete_pickup(farmer, order.id, pickup_code="123456")


def test_complete_pickup_on_a_delivery_order_is_rejected(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, delivery_method=DeliveryMethod.FARMER_DELIVERY)

    with pytest.raises(PickupCodeNotIssuedError):
        OrderService(db).complete_pickup(farmer, order.id, pickup_code="123456")

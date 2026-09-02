"""No-driver-found resolution paths (Phase 13 spec §67-68) — a buyer whose
order is stuck in DRIVER_SEARCHING because dispatch permanently gave up
(`release_stale_delivery_job` marked the request FAILED) can either retry
the search or cancel the order; before this phase neither was reachable
(DRIVER_SEARCHING had no CANCELLED edge in the state graph at all). DB
required."""

from decimal import Decimal

import pytest

from app.core.exceptions import DeliverySearchNotFailedError, InvalidCancellationError
from app.models.enums import CancellationReason, DeliveryRequestStatus, OrderStatus
from app.schemas.order import OrderCancelRequest
from app.services.order_service import OrderService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_farmer,
    make_order,
)

# Phase 25: this whole file exercises driver-search retry/cancellation, so it
# opts into DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def _setup_failed_search(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(
        db, buyer, farmer, pickup, status=OrderStatus.DRIVER_SEARCHING, subtotal=Decimal("100000")
    )
    delivery_request = make_delivery_request(
        db, order, status=DeliveryRequestStatus.FAILED, cargo_weight_kg=Decimal("50")
    )
    return buyer, order, delivery_request


def test_retry_driver_search_resets_the_delivery_request(db):
    buyer, order, delivery_request = _setup_failed_search(db)
    make_available_driver(db)

    OrderService(db).retry_driver_search(buyer, order.id)

    db.refresh(delivery_request)
    assert delivery_request.status in (
        DeliveryRequestStatus.SEARCHING,
        DeliveryRequestStatus.ASSIGNED,
    )
    assert delivery_request.search_attempts == 0


def test_retry_driver_search_rejects_a_non_failed_search(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, status=OrderStatus.DRIVER_SEARCHING)
    make_delivery_request(db, order, status=DeliveryRequestStatus.SEARCHING)

    with pytest.raises(DeliverySearchNotFailedError):
        OrderService(db).retry_driver_search(buyer, order.id)


def test_retry_driver_search_rejects_an_order_not_in_driver_searching(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, status=OrderStatus.PENDING)

    with pytest.raises(DeliverySearchNotFailedError):
        OrderService(db).retry_driver_search(buyer, order.id)


def test_buyer_can_cancel_an_order_whose_driver_search_failed(db):
    buyer, order, delivery_request = _setup_failed_search(db)

    result = OrderService(db).cancel_order(
        buyer, order.id, OrderCancelRequest(reason=CancellationReason.OTHER, note="No driver found")
    )

    assert result.status == OrderStatus.CANCELLED


def test_buyer_cannot_cancel_a_still_searching_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, status=OrderStatus.DRIVER_SEARCHING)
    make_delivery_request(db, order, status=DeliveryRequestStatus.SEARCHING)

    with pytest.raises(InvalidCancellationError):
        OrderService(db).cancel_order(
            buyer, order.id, OrderCancelRequest(reason=CancellationReason.OTHER)
        )

"""Post-delivery rating (Phase 8 spec §40-41, test #29). DB required."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.core.exceptions import DuplicateRatingError, InvalidRatingError
from app.models.enums import DeliveryRequestStatus, DriverStatus, OrderStatus
from app.schemas.rating import RatingCreate
from app.services.order_status_service import OrderStatusService
from app.services.rating_service import RatingService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_assignment,
    make_farmer,
    make_order,
)


def _completed_order_with_driver(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, subtotal=Decimal("100000"))
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.DELIVERED)
    driver = make_available_driver(db, status=DriverStatus.AVAILABLE)
    make_driver_assignment(db, delivery_request, driver, completed_at=datetime.now(UTC))

    status_service = OrderStatusService(db)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
        OrderStatus.DRIVER_ASSIGNED,
        OrderStatus.DRIVER_ARRIVED,
        OrderStatus.PICKED_UP,
        OrderStatus.IN_TRANSIT,
        OrderStatus.DELIVERED,
        OrderStatus.COMPLETED,
    ):
        status_service.transition(order, status, changed_by_user_id=None)

    return buyer, order, farmer, driver


def test_ratable_targets_lists_farmer_and_driver_after_completion(db):
    buyer, order, farmer, driver = _completed_order_with_driver(db)

    targets = RatingService(db).ratable_targets(buyer, order.id)

    target_names = {t.target for t in targets}
    assert target_names == {"FARMER", "DRIVER"}
    assert all(t.already_rated is False for t in targets)


def test_rate_farmer_updates_average_rating(db):
    buyer, order, farmer, driver = _completed_order_with_driver(db)

    RatingService(db).rate(buyer, RatingCreate(order_id=order.id, target="FARMER", rating=5))

    db.refresh(farmer)
    assert farmer.rating == Decimal("5.00")


def test_rate_driver_updates_average_rating(db):
    buyer, order, farmer, driver = _completed_order_with_driver(db)

    RatingService(db).rate(buyer, RatingCreate(order_id=order.id, target="DRIVER", rating=4))

    db.refresh(driver)
    assert driver.rating == Decimal("4.00")


def test_cannot_rate_the_same_target_twice(db):
    buyer, order, farmer, driver = _completed_order_with_driver(db)
    service = RatingService(db)
    service.rate(buyer, RatingCreate(order_id=order.id, target="FARMER", rating=5))

    with pytest.raises(DuplicateRatingError):
        service.rate(buyer, RatingCreate(order_id=order.id, target="FARMER", rating=3))


def test_cannot_rate_an_order_that_is_not_completed(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)  # stays PENDING

    with pytest.raises(InvalidRatingError):
        RatingService(db).rate(buyer, RatingCreate(order_id=order.id, target="FARMER", rating=5))

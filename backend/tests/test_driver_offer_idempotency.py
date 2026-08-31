"""Idempotency-Key support on offer accept (Phase 13 spec §25) — a retried
accept with the same key returns the existing assignment instead of raising
a confusing "already assigned" error against the driver's own prior success.
Also covers `assignment_type` tagging (DRIVER_ACCEPT vs REASSIGNMENT). DB
required."""

from decimal import Decimal

from app.models.enums import AssignmentType, OrderStatus
from app.services.driver_offer_service import DriverOfferService
from app.services.order_status_service import OrderStatusService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_offer,
    make_farmer,
    make_order,
)


def _setup_ready_for_offer(db, **delivery_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, **delivery_kwargs)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
    ):
        OrderStatusService(db).transition(order, status, changed_by_user_id=None)
    return order, delivery_request


def test_accept_with_idempotency_key_sets_assignment_type_driver_accept(db):
    order, delivery_request = _setup_ready_for_offer(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)

    assignment = DriverOfferService(db).accept(driver, offer.id, idempotency_key="key-1")

    assert assignment.assignment_type == AssignmentType.DRIVER_ACCEPT
    assert assignment.idempotency_key == "key-1"


def test_retried_accept_with_same_key_returns_the_same_assignment(db):
    order, delivery_request = _setup_ready_for_offer(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)
    service = DriverOfferService(db)

    first = service.accept(driver, offer.id, idempotency_key="retry-key")
    second = service.accept(driver, offer.id, idempotency_key="retry-key")

    assert first.id == second.id


def test_accept_without_idempotency_key_still_works(db):
    order, delivery_request = _setup_ready_for_offer(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)

    assignment = DriverOfferService(db).accept(driver, offer.id)

    assert assignment.idempotency_key is None

"""Offer accept/reject + race-condition guard (Phase 8 spec §19-25, §23,
tests #14-17). DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import (
    DeliveryAlreadyAssignedError,
    OfferNotFoundError,
    OfferNotRespondableError,
    VehicleCapacityExceededError,
)
from app.models.enums import (
    DeliveryRequestStatus,
    DriverOfferStatus,
    DriverStatus,
    OrderStatus,
    RejectionReason,
)
from app.schemas.delivery import OfferRejectRequest
from app.services.driver_offer_service import DriverOfferService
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

# Phase 25: this whole file exercises driver offers, so it opts into
# DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def _setup(db, **delivery_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, **delivery_kwargs)
    return order, delivery_request


def test_accept_assigns_driver_and_updates_order(db):
    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)
    from app.services.order_status_service import OrderStatusService

    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.FARMER_ACCEPTED, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.PREPARING, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.READY_FOR_PICKUP, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.DRIVER_SEARCHING, changed_by_user_id=None)

    assignment = DriverOfferService(db).accept(driver, offer.id)

    assert assignment.driver_id == driver.id
    db.refresh(offer)
    assert offer.status == DriverOfferStatus.ACCEPTED
    db.refresh(delivery_request)
    assert delivery_request.status == DeliveryRequestStatus.ASSIGNED
    db.refresh(driver)
    assert driver.status == DriverStatus.BUSY
    assert order.status == OrderStatus.DRIVER_ASSIGNED


def test_accept_cancels_other_sent_offers(db):
    from app.services.order_status_service import OrderStatusService

    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))
    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    offer_a = make_driver_offer(db, delivery_request, driver_a)
    offer_b = make_driver_offer(db, delivery_request, driver_b)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
    ):
        OrderStatusService(db).transition(order, status, changed_by_user_id=None)

    DriverOfferService(db).accept(driver_a, offer_a.id)

    db.refresh(offer_b)
    assert offer_b.status == DriverOfferStatus.CANCELLED


def test_second_accept_after_assignment_raises_already_assigned(db):
    from app.services.order_status_service import OrderStatusService

    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))
    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    offer_a = make_driver_offer(db, delivery_request, driver_a)
    offer_b = make_driver_offer(db, delivery_request, driver_b)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
    ):
        OrderStatusService(db).transition(order, status, changed_by_user_id=None)

    service = DriverOfferService(db)
    service.accept(driver_a, offer_a.id)

    # driver_b's offer got auto-cancelled by driver_a's acceptance, so this
    # is exactly the race the row lock guards — a second accept must fail.
    with pytest.raises((DeliveryAlreadyAssignedError, OfferNotRespondableError)):
        service.accept(driver_b, offer_b.id)


def test_accept_rejects_insufficient_vehicle_capacity(db):
    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("5000"))
    driver = make_available_driver(db)  # default vehicle capacity 1000kg
    offer = make_driver_offer(db, delivery_request, driver)

    with pytest.raises(VehicleCapacityExceededError):
        DriverOfferService(db).accept(driver, offer.id)


def test_driver_cannot_accept_someone_elses_offer(db):
    order, delivery_request = _setup(db)
    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver_a)

    with pytest.raises(OfferNotFoundError):
        DriverOfferService(db).accept(driver_b, offer.id)


def test_reject_records_reason(db):
    order, delivery_request = _setup(db)
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)

    result = DriverOfferService(db).reject(
        driver, offer.id, OfferRejectRequest(reason=RejectionReason.TOO_FAR)
    )

    assert result.status == DriverOfferStatus.REJECTED
    assert result.rejection_reason == RejectionReason.TOO_FAR


def test_reject_triggers_immediate_retry_when_batch_empties(db):
    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("50"))
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)
    other_driver = make_available_driver(db)
    set_driver_location(db, other_driver, lat=41.3111, lng=69.2406)

    DriverOfferService(db).reject(driver, offer.id, OfferRejectRequest(reason=RejectionReason.BUSY))

    from app.repositories.delivery_repository import DriverOfferRepository

    offers = DriverOfferRepository(db).list_by_delivery_request(delivery_request.id)
    new_sent = [o for o in offers if o.status == DriverOfferStatus.SENT]
    assert any(o.driver_id == other_driver.id for o in new_sent)


def test_cannot_respond_to_an_already_rejected_offer(db):
    order, delivery_request = _setup(db)
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver, status=DriverOfferStatus.REJECTED)

    with pytest.raises(OfferNotRespondableError):
        DriverOfferService(db).accept(driver, offer.id)


def test_acceptance_rate_recomputed_after_accept(db):
    from app.services.order_status_service import OrderStatusService

    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
    ):
        OrderStatusService(db).transition(order, status, changed_by_user_id=None)

    DriverOfferService(db).accept(driver, offer.id)

    db.refresh(driver)
    assert driver.acceptance_rate == 100


def test_acceptance_rate_drops_after_rejects(db):
    order, delivery_request = _setup(db)
    driver = make_available_driver(db)
    offer_a = make_driver_offer(db, delivery_request, driver)
    service = DriverOfferService(db)
    service.reject(driver, offer_a.id, OfferRejectRequest(reason=RejectionReason.TOO_FAR))

    db.refresh(driver)
    assert driver.acceptance_rate == 0

    order_2, delivery_request_2 = _setup(db)
    offer_b = make_driver_offer(db, delivery_request_2, driver)
    from app.services.order_status_service import OrderStatusService

    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
    ):
        OrderStatusService(db).transition(order_2, status, changed_by_user_id=None)
    service.accept(driver, offer_b.id)

    db.refresh(driver)
    assert driver.acceptance_rate == 50  # 1 accepted / 2 respondable

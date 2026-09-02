"""Phase 16 critical-scenario tests — DB required (Postgres + PostGIS), not
executable in this sandbox (see repo verification notes). Covers the two
spec-flagged critical scenarios (accept race safety, price freeze) plus a
regression test for the OFFER_SENT bug caught during this phase's own build
(accept() would have rejected every single accept once find_and_offer()
started setting OFFER_SENT, had the race guard not been widened)."""

from decimal import Decimal

import pytest

from app.core.exceptions import DeliveryAlreadyAssignedError, PriceFrozenError
from app.models.enums import DeliveryRequestStatus, DriverOfferStatus, RejectionReason
from app.schemas.delivery import OfferRejectRequest
from app.services.delivery_fee_service import DeliveryFeeService
from app.services.driver_matching_service import DriverMatchingService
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

# Phase 25: this whole file exercises smart dispatch, so it opts into
# DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def _order_with_delivery_request(db, **kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db, lat=41.311081, lng=69.240562)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, **kwargs)
    return order, delivery_request


def test_find_and_offer_transitions_to_offer_sent_not_left_searching(db):
    """Regression: before this phase, any status-SEARCHING guard elsewhere
    in the codebase would silently stop working once offers went out,
    because nothing ever moved the request past SEARCHING. OFFER_SENT is
    the explicit signal "offers are out, waiting on a driver response.\" """
    order, delivery_request = _order_with_delivery_request(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    set_driver_location(db, driver, lat=41.312, lng=69.241)

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert len(offers) == 1
    assert delivery_request.status == DeliveryRequestStatus.OFFER_SENT


def test_accept_succeeds_from_offer_sent_status(db):
    """The critical bug this phase caught and fixed: accept()'s race guard
    originally only accepted from SEARCHING, but find_and_offer() now
    leaves the request in OFFER_SENT the moment offers exist — the exact
    state accept() is always called from in practice."""
    order, delivery_request = _order_with_delivery_request(
        db, status=DeliveryRequestStatus.OFFER_SENT, cargo_weight_kg=Decimal("100")
    )
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)

    assignment = DriverOfferService(db).accept(driver, offer.id)

    assert assignment.driver_id == driver.id
    assert delivery_request.status == DeliveryRequestStatus.ASSIGNED


def test_second_driver_accept_after_first_wins_is_rejected(db):
    """Critical race-condition scenario (spec) — two drivers each hold an
    offer on the same OFFER_SENT delivery; once the first accept commits
    (ASSIGNED), the second driver's accept must see that status through
    the row lock and be rejected, never double-assigned. A true concurrent
    -thread version of this same invariant is the 100-concurrent-driver
    -accept load test (spec §100), explicitly deferred — see the phase
    closing notes; this is the sequential half of the same guarantee."""
    order, delivery_request = _order_with_delivery_request(
        db, status=DeliveryRequestStatus.OFFER_SENT, cargo_weight_kg=Decimal("100")
    )
    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    offer_a = make_driver_offer(db, delivery_request, driver_a)
    offer_b = make_driver_offer(db, delivery_request, driver_b)

    service = DriverOfferService(db)
    service.accept(driver_a, offer_a.id)

    try:
        service.accept(driver_b, offer_b.id)
        raise AssertionError("expected DeliveryAlreadyAssignedError for the second accept")
    except DeliveryAlreadyAssignedError:
        pass


def test_price_frozen_after_accept_but_not_before(db):
    order, delivery_request = _order_with_delivery_request(
        db, status=DeliveryRequestStatus.OFFER_SENT, cargo_weight_kg=Decimal("100")
    )
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)

    fee_service = DeliveryFeeService(db)
    fee_service.assert_not_frozen(delivery_request)  # no assignment yet — must not raise

    DriverOfferService(db).accept(driver, offer.id)

    try:
        fee_service.assert_not_frozen(delivery_request)
        raise AssertionError("expected PriceFrozenError after a driver accepted")
    except PriceFrozenError:
        pass


def test_reject_reason_and_dispatch_log_are_recorded(db):
    order, delivery_request = _order_with_delivery_request(
        db, status=DeliveryRequestStatus.OFFER_SENT, cargo_weight_kg=Decimal("100")
    )
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)

    service = DriverOfferService(db)
    service.reject(driver, offer.id, OfferRejectRequest(reason=RejectionReason.TOO_FAR))

    assert offer.status == DriverOfferStatus.REJECTED
    logs = service.dispatch_logs.list_for_delivery(delivery_request.id)
    assert any(log.action == "OFFER_REJECTED" for log in logs)

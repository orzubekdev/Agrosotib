"""Driver matching engine — eligible-driver search, radius expansion,
capacity/vehicle-type filtering, offer batch creation (Phase 8 spec §14-22,
tests #9-10, #13). DB required."""

from decimal import Decimal

import pytest

from app.models.enums import DriverOfferStatus, VehicleType
from app.services.driver_matching_service import DriverMatchingService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_farmer,
    make_order,
    set_driver_location,
)

# Phase 25: this whole file exercises driver matching, so it opts into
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


def test_no_eligible_driver_leaves_request_searching(db):
    order, delivery_request = _order_with_delivery_request(db)

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert offers == []
    assert delivery_request.search_attempts == 1
    from app.models.enums import DeliveryRequestStatus

    assert delivery_request.status == DeliveryRequestStatus.SEARCHING


def test_nearby_available_driver_gets_an_offer(db):
    order, delivery_request = _order_with_delivery_request(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    set_driver_location(db, driver, lat=41.312, lng=69.241)  # ~150m from pickup

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert len(offers) == 1
    assert offers[0].driver_id == driver.id
    assert offers[0].status == DriverOfferStatus.SENT


def test_driver_too_far_outside_max_radius_is_not_offered(db):
    order, delivery_request = _order_with_delivery_request(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    set_driver_location(db, driver, lat=45.0, lng=75.0)  # far outside 30km

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert offers == []


def test_insufficient_vehicle_capacity_excludes_driver(db):
    order, delivery_request = _order_with_delivery_request(db, cargo_weight_kg=Decimal("2000"))
    driver = make_available_driver(db)  # default vehicle capacity is 1000kg
    set_driver_location(db, driver, lat=41.312, lng=69.241)

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert offers == []


def test_required_vehicle_type_filters_out_mismatched_drivers(db):
    order, delivery_request = _order_with_delivery_request(
        db, cargo_weight_kg=Decimal("100"), vehicle_type_required=VehicleType.REFRIGERATED_TRUCK
    )
    driver = make_available_driver(db)  # default vehicle_type is VAN
    set_driver_location(db, driver, lat=41.312, lng=69.241)

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert offers == []


def test_offline_driver_is_not_eligible(db):
    from app.models.enums import DriverStatus

    order, delivery_request = _order_with_delivery_request(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    driver.status = DriverStatus.OFFLINE
    db.flush()
    set_driver_location(db, driver, lat=41.312, lng=69.241)

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert offers == []


def test_batch_size_caps_number_of_offers(db):
    from app.core.config import get_settings

    order, delivery_request = _order_with_delivery_request(db, cargo_weight_kg=Decimal("50"))
    for _ in range(get_settings().driver_offers_batch_size + 3):
        driver = make_available_driver(db)
        set_driver_location(db, driver, lat=41.3111, lng=69.2406)

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert len(offers) == get_settings().driver_offers_batch_size


def test_expired_document_vehicle_excludes_driver(db):
    from datetime import UTC, datetime, timedelta

    from app.models.driver import VehicleDocument
    from app.models.enums import VehicleDocumentType

    order, delivery_request = _order_with_delivery_request(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    set_driver_location(db, driver, lat=41.312, lng=69.241)
    vehicle = driver.vehicles[0]
    db.add(
        VehicleDocument(
            vehicle_id=vehicle.id,
            document_type=VehicleDocumentType.INSURANCE,
            file_url="https://x/doc.pdf",
            expires_at=datetime.now(UTC) - timedelta(days=1),
        )
    )
    db.flush()

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert offers == []

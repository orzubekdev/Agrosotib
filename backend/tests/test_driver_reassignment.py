"""Admin driver reassignment (Phase 11 spec §24, tests #11). DB required."""

import uuid

import pytest

from app.core.exceptions import DriverNotFoundError, DriverReassignmentNotPossibleError
from app.models.enums import (
    AssignmentType,
    DeliveryRequestStatus,
    DriverStatus,
    OrderStatus,
    UserRole,
)
from app.services.delivery_service import DeliveryService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_assignment,
    make_farmer,
    make_order,
    make_user,
)

# Phase 25: this whole file exercises admin driver reassignment, so it opts
# into DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def _order_with_delivery(db, *, delivery_status=DeliveryRequestStatus.SEARCHING):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address, status=OrderStatus.DRIVER_SEARCHING)
    delivery_request = make_delivery_request(db, order, status=delivery_status)
    return order, delivery_request


def test_reassign_from_searching_assigns_a_new_driver_directly(db):
    order, delivery_request = _order_with_delivery(db)
    new_driver = make_available_driver(db)
    admin_user = make_user(db, UserRole.ADMIN)
    db.commit()

    service = DeliveryService(db)
    assignment = service.admin_reassign(
        admin_user, delivery_request.id, new_driver.id, reason="test reassignment"
    )

    assert assignment.driver_id == new_driver.id
    assert assignment.cancelled_at is None
    db.refresh(delivery_request)
    assert delivery_request.status == DeliveryRequestStatus.ASSIGNED
    db.refresh(order)
    assert order.status == OrderStatus.DRIVER_ASSIGNED


def test_reassign_from_assigned_unassigns_the_old_driver(db):
    order, delivery_request = _order_with_delivery(
        db, delivery_status=DeliveryRequestStatus.ASSIGNED
    )
    old_driver = make_available_driver(db, status=DriverStatus.BUSY)
    old_assignment = make_driver_assignment(db, delivery_request, old_driver)
    new_driver = make_available_driver(db)
    admin_user = make_user(db, UserRole.ADMIN)
    db.commit()

    service = DeliveryService(db)
    new_assignment = service.admin_reassign(
        admin_user, delivery_request.id, new_driver.id, reason=None
    )

    db.refresh(old_assignment)
    assert old_assignment.cancelled_at is not None
    db.refresh(old_driver)
    assert old_driver.status == DriverStatus.AVAILABLE
    assert new_assignment.driver_id == new_driver.id
    db.refresh(new_driver)
    assert new_driver.status == DriverStatus.BUSY


def test_reassign_to_unknown_driver_raises(db):
    _, delivery_request = _order_with_delivery(db)
    admin_user = make_user(db, UserRole.ADMIN)
    db.commit()

    with pytest.raises(DriverNotFoundError):
        DeliveryService(db).admin_reassign(
            admin_user, delivery_request.id, uuid.uuid4(), reason=None
        )


def test_reassign_a_delivered_delivery_is_rejected(db):
    _, delivery_request = _order_with_delivery(db, delivery_status=DeliveryRequestStatus.DELIVERED)
    new_driver = make_available_driver(db)
    admin_user = make_user(db, UserRole.ADMIN)
    db.commit()

    with pytest.raises(DriverReassignmentNotPossibleError):
        DeliveryService(db).admin_reassign(
            admin_user, delivery_request.id, new_driver.id, reason=None
        )


def test_reassign_tags_the_new_assignment_as_reassignment_type(db):
    """Phase 13 spec §31-32 — assignment history distinguishes how a driver
    got assigned (DRIVER_ACCEPT vs ADMIN_ASSIGN vs REASSIGNMENT)."""
    order, delivery_request = _order_with_delivery(db)
    new_driver = make_available_driver(db)
    admin_user = make_user(db, UserRole.ADMIN)
    db.commit()

    assignment = DeliveryService(db).admin_reassign(
        admin_user, delivery_request.id, new_driver.id, reason="test"
    )

    assert assignment.assignment_type == AssignmentType.REASSIGNMENT


def test_admin_candidate_drivers_excludes_the_current_driver(db):
    order, delivery_request = _order_with_delivery(
        db, delivery_status=DeliveryRequestStatus.ASSIGNED
    )
    current_driver = make_available_driver(db, status=DriverStatus.BUSY)
    make_driver_assignment(db, delivery_request, current_driver)
    other_driver = make_available_driver(db)
    db.commit()

    candidates = DeliveryService(db).admin_candidate_drivers(delivery_request.id)
    candidate_ids = {d.id for d, _distance in candidates}
    assert other_driver.id in candidate_ids
    assert current_driver.id not in candidate_ids

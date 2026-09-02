"""Assignment lifecycle, delivery code, driver cancellation/reassignment
(Phase 8 spec §28-32, §33-34, §51, tests #18-26). DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import (
    DeliveryCodeAttemptsExceededError,
    InvalidDeliveryCodeError,
    InvalidDeliveryTransitionError,
)
from app.models.enums import (
    DeliveryRequestStatus,
    DriverCancellationReason,
    DriverStatus,
    OrderStatus,
    TransactionType,
)
from app.schemas.delivery import DriverCancelDeliveryRequest
from app.services.delivery_service import DeliveryService
from app.services.order_status_service import OrderStatusService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_assignment,
    make_farmer,
    make_order,
)

# Phase 25: this whole file exercises the driver delivery lifecycle end to
# end, so it opts into DRIVER_LOGISTICS_ENABLED=true (default is false) via
# the shared conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def _assigned_order(db, **delivery_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, subtotal=Decimal("1000000"))
    delivery_request = make_delivery_request(
        db, order, status=DeliveryRequestStatus.ASSIGNED, **delivery_kwargs
    )
    driver = make_available_driver(db, status=DriverStatus.BUSY)
    assignment = make_driver_assignment(db, delivery_request, driver)

    status_service = OrderStatusService(db)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.DRIVER_SEARCHING,
        OrderStatus.DRIVER_ASSIGNED,
    ):
        status_service.transition(order, status, changed_by_user_id=None)

    return order, delivery_request, driver, assignment


def test_full_lifecycle_arrived_to_complete(db):
    order, delivery_request, driver, assignment = _assigned_order(db, total_price=Decimal("50000"))
    service = DeliveryService(db)

    service.mark_arrived(driver, delivery_request.id)
    assert delivery_request.status == DeliveryRequestStatus.DRIVER_ARRIVED

    service.mark_picked_up(driver, delivery_request.id)
    assert delivery_request.status == DeliveryRequestStatus.PICKED_UP

    service.start_transit(driver, delivery_request.id)
    assert delivery_request.status == DeliveryRequestStatus.IN_TRANSIT
    assert delivery_request.delivery_code_hash is not None

    # Recover the plaintext code the way the buyer would (via notification data).
    from app.models.notification import Notification

    notification = (
        db.query(Notification)
        .filter(Notification.user_id == order.buyer.user_id, Notification.data.isnot(None))
        .order_by(Notification.created_at.desc())
        .first()
    )
    code = notification.data["delivery_code"]

    service.complete(driver, delivery_request.id, delivery_code=code)

    assert delivery_request.status == DeliveryRequestStatus.DELIVERED
    assert order.status == OrderStatus.COMPLETED
    db.refresh(driver)
    assert driver.status == DriverStatus.AVAILABLE
    assert driver.total_deliveries == 1

    from app.models.payment import Transaction

    payout = (
        db.query(Transaction)
        .filter(Transaction.order_id == order.id, Transaction.type == TransactionType.DRIVER_PAYOUT)
        .one()
    )
    assert payout.amount == Decimal("50000")


def test_cannot_skip_a_stage(db):
    order, delivery_request, driver, assignment = _assigned_order(db)
    with pytest.raises(InvalidDeliveryTransitionError):
        DeliveryService(db).mark_picked_up(driver, delivery_request.id)  # skipped arrived


def test_wrong_delivery_code_is_rejected_and_counts_as_an_attempt(db):
    order, delivery_request, driver, assignment = _assigned_order(db)
    service = DeliveryService(db)
    service.mark_arrived(driver, delivery_request.id)
    service.mark_picked_up(driver, delivery_request.id)
    service.start_transit(driver, delivery_request.id)

    with pytest.raises(InvalidDeliveryCodeError):
        service.complete(driver, delivery_request.id, delivery_code="000000")

    db.refresh(delivery_request)
    assert delivery_request.delivery_code_attempts == 1


def test_too_many_wrong_attempts_locks_out(db):
    from app.core.config import get_settings

    order, delivery_request, driver, assignment = _assigned_order(db)
    service = DeliveryService(db)
    service.mark_arrived(driver, delivery_request.id)
    service.mark_picked_up(driver, delivery_request.id)
    service.start_transit(driver, delivery_request.id)

    for _ in range(get_settings().delivery_code_max_attempts):
        with pytest.raises(InvalidDeliveryCodeError):
            service.complete(driver, delivery_request.id, delivery_code="000000")

    with pytest.raises(DeliveryCodeAttemptsExceededError):
        service.complete(driver, delivery_request.id, delivery_code="000000")


def test_driver_cancellation_reassigns_to_searching(db):
    order, delivery_request, driver, assignment = _assigned_order(db)

    DeliveryService(db).cancel(
        driver,
        delivery_request.id,
        DriverCancelDeliveryRequest(reason=DriverCancellationReason.EMERGENCY),
    )

    db.refresh(delivery_request)
    assert delivery_request.status == DeliveryRequestStatus.SEARCHING
    db.refresh(driver)
    assert driver.status == DriverStatus.AVAILABLE
    db.refresh(assignment)
    assert assignment.cancelled_at is not None
    assert assignment.cancellation_reason == DriverCancellationReason.EMERGENCY
    assert order.status == OrderStatus.DRIVER_SEARCHING


def test_cannot_cancel_after_pickup(db):
    order, delivery_request, driver, assignment = _assigned_order(db)
    service = DeliveryService(db)
    service.mark_arrived(driver, delivery_request.id)
    service.mark_picked_up(driver, delivery_request.id)

    with pytest.raises(InvalidDeliveryTransitionError):
        service.cancel(
            driver,
            delivery_request.id,
            DriverCancelDeliveryRequest(reason=DriverCancellationReason.OTHER),
        )


def test_another_driver_cannot_act_on_someone_elses_assignment(db):
    from app.core.exceptions import ForbiddenError

    order, delivery_request, driver, assignment = _assigned_order(db)
    other_driver = make_available_driver(db)

    with pytest.raises(ForbiddenError):
        DeliveryService(db).mark_arrived(other_driver, delivery_request.id)

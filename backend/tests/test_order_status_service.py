"""Order state machine (Phase 7 spec §44, test #18) + group status recompute
(test #32) + farmer payout on completion (test #23). DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import InvalidOrderTransitionError
from app.models.enums import OrderGroupStatus, OrderStatus, TransactionType
from app.models.payment import Transaction
from app.services.order_status_service import OrderStatusService
from tests.factories import make_address, make_buyer, make_farmer, make_order, make_order_group


def test_valid_transition_updates_status_and_history(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)

    service = OrderStatusService(db)
    service.transition(order, OrderStatus.CONFIRMED, changed_by_user_id=buyer.user_id)

    assert order.status == OrderStatus.CONFIRMED
    assert order.confirmed_at is not None
    assert len(order.status_history) == 1
    assert order.status_history[0].old_status == OrderStatus.PENDING
    assert order.status_history[0].new_status == OrderStatus.CONFIRMED


def test_invalid_transition_is_rejected(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)

    service = OrderStatusService(db)
    with pytest.raises(InvalidOrderTransitionError):
        service.transition(order, OrderStatus.DELIVERED, changed_by_user_id=buyer.user_id)


def test_cancellation_only_reachable_from_early_statuses(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)

    service = OrderStatusService(db)
    service.transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    service.transition(order, OrderStatus.FARMER_ACCEPTED, changed_by_user_id=None)
    service.transition(order, OrderStatus.PREPARING, changed_by_user_id=None)

    with pytest.raises(InvalidOrderTransitionError):
        service.transition(order, OrderStatus.CANCELLED, changed_by_user_id=None)


def test_completed_order_creates_farmer_payout_transaction(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address, subtotal=Decimal("1000000"))

    service = OrderStatusService(db)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.COMPLETED,
    ):
        service.transition(order, status, changed_by_user_id=None)

    assert order.completed_at is not None
    payout = (
        db.query(Transaction)
        .filter(Transaction.order_id == order.id, Transaction.type == TransactionType.FARMER_PAYOUT)
        .one()
    )
    assert payout.amount == Decimal("950000.00")  # 1_000_000 - 5% default commission


def test_recompute_group_status_all_pending(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    group = make_order_group(db, buyer)
    make_order(db, buyer, farmer, address, order_group=group)
    make_order(db, buyer, farmer, address, order_group=group)
    db.refresh(group)

    service = OrderStatusService(db)
    service.recompute_group_status(group)
    assert group.status == OrderGroupStatus.PENDING


def test_recompute_group_status_partially_completed(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    group = make_order_group(db, buyer)
    order_a = make_order(db, buyer, farmer, address, order_group=group)
    order_b = make_order(db, buyer, farmer, address, order_group=group)
    order_c = make_order(db, buyer, farmer, address, order_group=group)
    db.refresh(group)

    service = OrderStatusService(db)
    for order in (order_a, order_b):
        for status in (
            OrderStatus.CONFIRMED,
            OrderStatus.FARMER_ACCEPTED,
            OrderStatus.PREPARING,
            OrderStatus.READY_FOR_PICKUP,
            OrderStatus.COMPLETED,
        ):
            service.transition(order, status, changed_by_user_id=None)
    service.transition(order_c, OrderStatus.CANCELLED, changed_by_user_id=None)

    service.recompute_group_status(group)
    assert group.status == OrderGroupStatus.PARTIALLY_COMPLETED


def test_recompute_group_status_all_completed(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    group = make_order_group(db, buyer)
    order = make_order(db, buyer, farmer, address, order_group=group)
    db.refresh(group)

    service = OrderStatusService(db)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.COMPLETED,
    ):
        service.transition(order, status, changed_by_user_id=None)

    service.recompute_group_status(group)
    assert group.status == OrderGroupStatus.COMPLETED

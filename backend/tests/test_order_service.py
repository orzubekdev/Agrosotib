"""Farmer accept/reject/preparing/ready + buyer cancellation (Phase 7 spec
§17-22, tests #12-17). DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import InvalidCancellationError, InvalidOrderTransitionError
from app.models.enums import CancellationReason, OrderStatus, ProductStatus
from app.schemas.order import OrderCancelRequest, OrderRejectRequest
from app.services.order_service import OrderService
from app.services.order_status_service import OrderStatusService
from tests.factories import (
    make_address,
    make_buyer,
    make_farmer,
    make_order,
    make_order_group,
    make_product,
)


def _order_with_item(db, buyer, farmer, address, **kwargs):
    from app.models.order import OrderItem

    product = kwargs.pop("product", None) or make_product(
        db, farmer, available_quantity=Decimal("80")
    )
    order = make_order(db, buyer, farmer, address, **kwargs)
    db.add(
        OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name_snapshot=product.name,
            unit_price=product.price,
            quantity=Decimal("20"),
            unit=product.unit,
            total_price=product.price * Decimal("20"),
        )
    )
    db.flush()
    db.refresh(order)
    return order, product


def test_farmer_accept_moves_confirmed_to_farmer_accepted(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)

    result = OrderService(db).accept_order(farmer, order.id)
    assert result.status == OrderStatus.FARMER_ACCEPTED


def test_farmer_cannot_accept_another_farmers_order(db):
    from app.core.exceptions import OrderNotFoundError

    buyer = make_buyer(db)
    farmer_a = make_farmer(db)
    farmer_b = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer_a, address)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)

    with pytest.raises(OrderNotFoundError):
        OrderService(db).accept_order(farmer_b, order.id)


def test_farmer_reject_restocks_product(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order, product = _order_with_item(db, buyer, farmer, address)
    product.status = ProductStatus.OUT_OF_STOCK
    product.available_quantity = Decimal("0")
    db.flush()

    result = OrderService(db).reject_order(
        farmer, order.id, OrderRejectRequest(reason=CancellationReason.PRODUCT_UNAVAILABLE)
    )

    assert result.status == OrderStatus.CANCELLED
    db.refresh(product)
    assert product.available_quantity == Decimal("20.00")
    assert product.status == ProductStatus.ACTIVE


def test_farmer_cannot_reject_a_non_pending_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)

    with pytest.raises(InvalidOrderTransitionError):
        OrderService(db).reject_order(
            farmer, order.id, OrderRejectRequest(reason=CancellationReason.OTHER)
        )


def test_farmer_preparing_and_ready_pickup_flow(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.FARMER_ACCEPTED, changed_by_user_id=None)

    service = OrderService(db)
    preparing = service.mark_preparing(farmer, order.id)
    assert preparing.status == OrderStatus.PREPARING

    ready = service.mark_ready(farmer, order.id)
    assert ready.status == OrderStatus.READY_FOR_PICKUP


def test_buyer_cancel_allowed_from_pending(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order, product = _order_with_item(db, buyer, farmer, address)

    result = OrderService(db).cancel_order(
        buyer, order.id, OrderCancelRequest(reason=CancellationReason.CUSTOMER_CHANGED_MIND)
    )

    assert result.status == OrderStatus.CANCELLED
    assert result.cancellation_reason == CancellationReason.CUSTOMER_CHANGED_MIND


def test_buyer_cancel_rejected_once_preparing(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    status_service = OrderStatusService(db)
    status_service.transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    status_service.transition(order, OrderStatus.FARMER_ACCEPTED, changed_by_user_id=None)
    status_service.transition(order, OrderStatus.PREPARING, changed_by_user_id=None)

    with pytest.raises(InvalidCancellationError):
        OrderService(db).cancel_order(
            buyer, order.id, OrderCancelRequest(reason=CancellationReason.CUSTOMER_CHANGED_MIND)
        )


def test_order_group_appears_partially_completed_after_mixed_outcomes(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    group = make_order_group(db, buyer)
    order_a = make_order(db, buyer, farmer, address, order_group=group)
    order_b = make_order(db, buyer, farmer, address, order_group=group)
    db.refresh(group)

    OrderService(db).cancel_order(
        buyer, order_a.id, OrderCancelRequest(reason=CancellationReason.CUSTOMER_CHANGED_MIND)
    )
    status_service = OrderStatusService(db)
    for status in (
        OrderStatus.CONFIRMED,
        OrderStatus.FARMER_ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY_FOR_PICKUP,
        OrderStatus.COMPLETED,
    ):
        status_service.transition(order_b, status, changed_by_user_id=None)
    status_service.recompute_group_status(group)

    from app.models.enums import OrderGroupStatus

    assert group.status == OrderGroupStatus.PARTIALLY_COMPLETED

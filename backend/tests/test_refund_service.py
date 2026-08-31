"""Refund request -> admin approve/reject -> provider refund (Phase 10 spec
§32-36, tests #18-21). DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import RefundAmountExceedsPaidError, RefundNotApprovableError
from app.models.enums import (
    PaymentStatus,
    RefundReason,
    RefundStatus,
    RefundType,
    WalletOwnerType,
)
from app.services.payment_service import PaymentService
from app.services.refund_service import RefundService
from app.services.wallet_service import WalletService
from tests.factories import make_address, make_buyer, make_farmer, make_order


def _paid_order(db, **order_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address, **order_kwargs)
    PaymentService(db).pay(order)
    db.refresh(order)
    return order, buyer


def test_request_full_refund_defaults_to_remaining_paid_amount(db):
    order, buyer = _paid_order(db, subtotal=Decimal("1000000"))
    refund = RefundService(db).request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST)

    assert refund.type == RefundType.FULL_REFUND
    assert refund.status == RefundStatus.REFUND_PENDING
    assert refund.amount == Decimal(str(order.total_amount))


def test_request_partial_refund(db):
    order, buyer = _paid_order(db, subtotal=Decimal("1000000"))
    refund = RefundService(db).request_refund(
        buyer, order, reason=RefundReason.DAMAGED_PRODUCT, amount=Decimal("50000")
    )
    assert refund.type == RefundType.PARTIAL_REFUND
    assert refund.amount == Decimal("50000")


def test_refund_amount_cannot_exceed_paid_amount(db):
    order, buyer = _paid_order(db, subtotal=Decimal("100000"))
    with pytest.raises(RefundAmountExceedsPaidError):
        RefundService(db).request_refund(
            buyer,
            order,
            reason=RefundReason.BUYER_REQUEST,
            amount=Decimal(str(order.total_amount)) + Decimal("1"),
        )


def test_cumulative_refunds_cannot_exceed_paid_amount(db):
    order, buyer = _paid_order(db, subtotal=Decimal("100000"))
    service = RefundService(db)
    total = Decimal(str(order.total_amount))
    first = service.request_refund(
        buyer, order, reason=RefundReason.BUYER_REQUEST, amount=total / 2
    )
    service.admin_approve(buyer.user_id, first.id)  # any user id — admin gate is at the API layer

    # The first refund already consumed half; a second request for the full
    # remaining amount should succeed, but exceeding it should not.
    with pytest.raises(RefundAmountExceedsPaidError):
        service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST, amount=total)


def test_duplicate_in_flight_refund_is_blocked_by_amount_check(db):
    order, buyer = _paid_order(db, subtotal=Decimal("100000"))
    service = RefundService(db)
    total = Decimal(str(order.total_amount))
    service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST, amount=total)

    with pytest.raises(RefundAmountExceedsPaidError):
        service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST, amount=total)


def test_admin_approve_processes_refund_and_updates_payment_status(db):
    order, buyer = _paid_order(db, subtotal=Decimal("100000"))
    service = RefundService(db)
    refund = service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST)

    approved = service.admin_approve(buyer.user_id, refund.id)

    assert approved.status == RefundStatus.REFUNDED
    assert approved.refunded_at is not None
    from app.repositories.payment_repository import PaymentRepository

    payment = PaymentRepository(db).get_by_order(order.id)
    assert payment.status == PaymentStatus.REFUNDED
    assert Decimal(str(payment.refunded_amount)) == refund.amount


def test_admin_approve_reverses_farmer_pending_earning(db):
    order, buyer = _paid_order(db, subtotal=Decimal("1000000"))
    wallets = WalletService(db)
    before = wallets.get_or_create(WalletOwnerType.FARMER, order.farmer_id).pending_balance

    service = RefundService(db)
    refund = service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST)
    service.admin_approve(buyer.user_id, refund.id)

    after = wallets.get_or_create(WalletOwnerType.FARMER, order.farmer_id).pending_balance
    assert after < before


def test_admin_reject_leaves_payment_paid(db):
    order, buyer = _paid_order(db, subtotal=Decimal("100000"))
    service = RefundService(db)
    refund = service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST)

    rejected = service.admin_reject(buyer.user_id, refund.id, "Not eligible")

    assert rejected.status == RefundStatus.REJECTED
    from app.repositories.payment_repository import PaymentRepository

    payment = PaymentRepository(db).get_by_order(order.id)
    assert payment.status == PaymentStatus.PAID


def test_cannot_approve_an_already_approved_refund(db):
    order, buyer = _paid_order(db, subtotal=Decimal("100000"))
    service = RefundService(db)
    refund = service.request_refund(buyer, order, reason=RefundReason.BUYER_REQUEST)
    service.admin_approve(buyer.user_id, refund.id)

    with pytest.raises(RefundNotApprovableError):
        service.admin_approve(buyer.user_id, refund.id)


def test_auto_request_full_refund_on_cancellation(db):
    order, buyer = _paid_order(db, subtotal=Decimal("100000"))
    refund = RefundService(db).auto_request_full_refund(order)

    assert refund is not None
    assert refund.status == RefundStatus.REFUND_PENDING
    assert refund.type == RefundType.FULL_REFUND


def test_auto_request_full_refund_is_noop_for_unpaid_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)

    refund = RefundService(db).auto_request_full_refund(order)
    assert refund is None

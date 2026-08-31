"""Payment success/failure/retry + ledger (Phase 7 spec §26-29, tests
#19-22). DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import PaymentAlreadyPaidError, PaymentNotRetryableError
from app.models.enums import OrderStatus, PaymentStatus, TransactionType
from app.models.payment import Transaction
from app.services.payment_service import MockPaymentProvider, PaymentService
from tests.factories import make_address, make_buyer, make_farmer, make_order


def test_successful_payment_confirms_order_and_writes_ledger(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address, subtotal=Decimal("1000000"))

    payment = PaymentService(db).pay(order)

    assert payment.status == PaymentStatus.PAID
    assert payment.paid_at is not None
    assert order.status == OrderStatus.CONFIRMED

    ledger = db.query(Transaction).filter(Transaction.order_id == order.id).all()
    types = {t.type for t in ledger}
    assert types == {TransactionType.BUYER_PAYMENT, TransactionType.PLATFORM_COMMISSION}
    commission_row = next(t for t in ledger if t.type == TransactionType.PLATFORM_COMMISSION)
    assert commission_row.amount == Decimal("50000.00")  # 5% default rate


def test_paying_an_already_paid_order_raises(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    service = PaymentService(db)
    service.pay(order)

    with pytest.raises(PaymentAlreadyPaidError):
        service.pay(order)


def test_failed_payment_leaves_order_pending(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)

    service = PaymentService(db, provider=MockPaymentProvider(should_fail=lambda p: True))
    payment = service.pay(order)

    assert payment.status == PaymentStatus.FAILED
    assert order.status == OrderStatus.PENDING


def test_retry_after_failure_can_succeed(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)

    failing_service = PaymentService(db, provider=MockPaymentProvider(should_fail=lambda p: True))
    failing_service.pay(order)
    assert order.status == OrderStatus.PENDING

    succeeding_service = PaymentService(db)
    retried = succeeding_service.retry(order)

    assert retried.status == PaymentStatus.PAID
    assert order.status == OrderStatus.CONFIRMED


def test_retry_a_never_attempted_order_raises(db):
    from app.core.exceptions import OrderNotFoundError

    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)

    with pytest.raises(OrderNotFoundError):
        PaymentService(db).retry(order)


def test_retry_a_paid_payment_is_rejected(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    service = PaymentService(db)
    service.pay(order)

    with pytest.raises(PaymentNotRetryableError):
        service.retry(order)

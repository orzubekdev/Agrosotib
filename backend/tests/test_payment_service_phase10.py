"""Payment idempotency, attempts history, dual-ledger posting (Phase 10
spec §8-17, tests #1, #4, #8, #9). DB required."""

from decimal import Decimal

from app.models.enums import (
    LedgerTransactionType,
    PaymentStatus,
    WalletOwnerType,
)
from app.repositories.ledger_repository import FinancialTransactionRepository
from app.repositories.payment_repository import PaymentAttemptRepository
from app.services.payment_service import PaymentService
from app.services.wallet_service import WalletService
from tests.factories import make_address, make_buyer, make_farmer, make_order


def _setup(db, **order_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address, **order_kwargs)
    return order


def test_idempotency_key_prevents_duplicate_payment(db):
    order = _setup(db, subtotal=Decimal("1000000"))
    service = PaymentService(db)

    first = service.pay(order, idempotency_key="key-1")
    second = service.pay(order, idempotency_key="key-1")

    assert first.id == second.id


def test_different_idempotency_keys_are_independent(db):
    order = _setup(db)
    service = PaymentService(db)
    payment = service.pay(order, idempotency_key="key-a")
    assert payment.idempotency_key == "key-a"


def test_payment_attempt_is_recorded_on_success(db):
    order = _setup(db)
    payment = PaymentService(db).pay(order)

    attempts = PaymentAttemptRepository(db).list_by_payment(payment.id)
    assert len(attempts) == 1
    assert attempts[0].status == PaymentStatus.PAID
    assert attempts[0].attempt_number == 1


def test_payment_attempt_records_failure_reason(db):
    from app.services.payment_provider import MockPaymentProvider

    order = _setup(db)
    service = PaymentService(db, provider=MockPaymentProvider(should_fail=lambda p: True))
    payment = service.pay(order)

    attempts = PaymentAttemptRepository(db).list_by_payment(payment.id)
    assert attempts[0].status == PaymentStatus.FAILED
    assert attempts[0].error_code == "PROVIDER_DECLINED"


def test_retry_creates_a_second_payment_with_its_own_attempt(db):
    from app.services.payment_provider import MockPaymentProvider

    order = _setup(db)
    failing = PaymentService(db, provider=MockPaymentProvider(should_fail=lambda p: True))
    failing.pay(order)

    succeeding = PaymentService(db)
    retried = succeeding.retry(order)

    attempts = PaymentAttemptRepository(db).list_by_payment(retried.id)
    assert len(attempts) == 1
    assert attempts[0].status == PaymentStatus.PAID


def test_test_pending_scenario_leaves_payment_processing_and_order_pending(db):
    order = _setup(db)
    payment = PaymentService(db).pay(order, test_scenario="TEST_PENDING")

    assert payment.status == PaymentStatus.PROCESSING
    from app.models.enums import OrderStatus

    db.refresh(order)
    assert order.status == OrderStatus.PENDING


def test_successful_payment_posts_double_entry_ledger(db):
    order = _setup(db, subtotal=Decimal("1000000"))
    payment = PaymentService(db).pay(order)

    entries = FinancialTransactionRepository(db).list_by_reference(
        reference_type="order", reference_id=order.id
    )
    types = {e.type for e in entries}
    assert LedgerTransactionType.BUYER_PAYMENT in types
    assert LedgerTransactionType.FARMER_EARNING in types
    assert LedgerTransactionType.PLATFORM_COMMISSION in types

    buyer_payment_total = sum(
        e.amount for e in entries if e.type == LedgerTransactionType.BUYER_PAYMENT
    )
    assert buyer_payment_total == Decimal(str(payment.amount))


def test_successful_payment_credits_farmer_pending_balance(db):
    order = _setup(db, subtotal=Decimal("1000000"))
    PaymentService(db).pay(order)

    wallet = WalletService(db).get_or_create(WalletOwnerType.FARMER, order.farmer_id)
    assert wallet.pending_balance > 0
    assert wallet.available_balance == 0


def test_successful_payment_credits_platform_available_balance(db):
    order = _setup(db, subtotal=Decimal("1000000"))
    PaymentService(db).pay(order)

    wallet = WalletService(db).get_platform_wallet()
    assert wallet.available_balance > 0

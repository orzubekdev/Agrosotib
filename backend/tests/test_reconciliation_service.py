"""Provider reconciliation + per-order ledger balance validation (Phase 10
spec §48, §68-69, tests #26, #30). DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import FinancialLedgerMismatchError
from app.models.enums import LedgerTransactionType
from app.models.financial_audit_log import FinancialAuditLog
from app.services.ledger_service import LedgerService, account_for
from app.services.payment_service import MockPaymentProvider, PaymentService
from app.services.reconciliation_service import ReconciliationService
from tests.factories import make_address, make_buyer, make_farmer, make_order


def test_check_order_balance_passes_for_a_correctly_posted_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address, subtotal=Decimal("1000000"))
    PaymentService(db).pay(order)

    assert ReconciliationService(db).check_order_balance(order.id) is True


def test_check_order_balance_raises_on_artificial_mismatch(db):
    import uuid

    order_id = uuid.uuid4()
    ledger = LedgerService(db)
    ledger.record(
        type=LedgerTransactionType.BUYER_PAYMENT,
        reference_type="order",
        reference_id=order_id,
        from_account=account_for("BUYER", uuid.uuid4()),
        to_account=account_for("PLATFORM"),
        amount=Decimal("100000"),
    )
    # Deliberately post less than the buyer payment on the outflow side.
    ledger.record(
        type=LedgerTransactionType.FARMER_EARNING,
        reference_type="order",
        reference_id=order_id,
        from_account=account_for("PLATFORM"),
        to_account=account_for("FARMER", uuid.uuid4()),
        amount=Decimal("50000"),
    )

    with pytest.raises(FinancialLedgerMismatchError):
        ReconciliationService(db).check_order_balance(order_id)


def test_check_order_balance_is_a_noop_for_an_order_with_no_ledger_entries(db):
    import uuid

    assert ReconciliationService(db).check_order_balance(uuid.uuid4()) is True


def test_reconcile_payment_matches_when_status_agrees(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    payment = PaymentService(db).pay(order)

    matches = ReconciliationService(db).reconcile_payment(payment, MockPaymentProvider())
    assert matches is True


def test_reconcile_payment_logs_audit_on_mismatch(db):
    from app.models.enums import PaymentStatus
    from app.services.payment_provider import ProviderResult

    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    payment = PaymentService(db).pay(order)

    class _DisagreeingProvider(MockPaymentProvider):
        def get_payment_status(self, payment):
            return ProviderResult(
                success=False, provider_payment_id="x", status=PaymentStatus.FAILED
            )

    matches = ReconciliationService(db).reconcile_payment(payment, _DisagreeingProvider())
    assert matches is False

    from sqlalchemy import select

    log = db.scalars(
        select(FinancialAuditLog).where(FinancialAuditLog.reference_id == payment.id)
    ).first()
    assert log is not None
    assert log.action == "PAYMENT_RECONCILIATION_ERROR"

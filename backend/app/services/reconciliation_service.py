"""Provider-vs-internal reconciliation + per-order ledger balance validation
(Phase 10 spec §48, §68-69).
"""

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import FinancialLedgerMismatchError
from app.models.enums import LedgerTransactionType
from app.models.financial_audit_log import FinancialAuditLog
from app.models.payment import Payment
from app.repositories.ledger_repository import (
    FinancialAuditLogRepository,
    FinancialTransactionRepository,
)
from app.repositories.payment_repository import PaymentRepository
from app.services.payment_provider import PaymentProvider

_TOLERANCE = Decimal("0.01")

_OUTFLOW_TYPES = (
    LedgerTransactionType.FARMER_EARNING,
    LedgerTransactionType.DRIVER_EARNING,
    LedgerTransactionType.PLATFORM_COMMISSION,
)


class ReconciliationService:
    def __init__(self, db: Session):
        self.db = db
        self.payments = PaymentRepository(db)
        self.ledger = FinancialTransactionRepository(db)
        self.audit = FinancialAuditLogRepository(db)

    def reconcile_payment(self, payment: Payment, provider: PaymentProvider) -> bool:
        """Compares what the provider reports for this payment against our
        own record. The mock provider has nothing external to diverge from
        (spec §66 — no real gateway this phase), so this mostly exercises
        the *architecture*: a real provider integration plugs into the same
        `provider.get_payment_status()` call, and a mismatch is recorded the
        same way regardless of which provider is behind it."""
        result = provider.get_payment_status(payment)
        matches = result.status == payment.status
        if not matches:
            self.audit.create(
                FinancialAuditLog(
                    action="PAYMENT_RECONCILIATION_ERROR",
                    reference_type="payment",
                    reference_id=payment.id,
                    amount=payment.amount,
                    currency=payment.currency,
                    log_metadata={
                        "provider_status": result.status.value,
                        "internal_status": payment.status.value,
                    },
                )
            )
            self.db.commit()
        return matches

    def check_order_balance(self, order_id: uuid.UUID) -> bool:
        """`TOTAL DEBIT == TOTAL CREDIT` for one order (spec §69) — every
        `BUYER_PAYMENT` posted for this order must exactly equal the sum of
        everything paid out of it (farmer earning + driver earning +
        platform commission, which covers both the product-leg commission
        and the delivery-leg margin — spec §68's worked examples both
        reduce to this one identity). Raises rather than returning a bool,
        since a mismatch here means the ledger itself is broken — there's
        no valid caller that should silently ignore it.
        """
        entries = self.ledger.list_by_reference(reference_type="order", reference_id=order_id)
        inflow = sum(
            (
                Decimal(str(e.amount))
                for e in entries
                if e.type == LedgerTransactionType.BUYER_PAYMENT
            ),
            Decimal("0"),
        )
        outflow = sum(
            (Decimal(str(e.amount)) for e in entries if e.type in _OUTFLOW_TYPES),
            Decimal("0"),
        )
        if inflow == 0:
            return True  # nothing posted yet for this order — nothing to check
        if abs(inflow - outflow) > _TOLERANCE:
            raise FinancialLedgerMismatchError(
                f"Order {order_id}: buyer payment {inflow} != payouts+commission {outflow}"
            )
        return True

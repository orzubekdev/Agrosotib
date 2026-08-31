"""Admin finance dashboard aggregation (Phase 10 spec §44-47) — GMV,
platform revenue, farmer/driver earnings, payouts, refunds, failed
payments. A thin read-only composition over the ledger/payout/refund/
payment repositories; not one of spec §54's named "core" services (payment/
wallet/ledger/commission/refund/payout/reconciliation) since it does no
money movement of its own, only reporting — same reasoning as Phase 9's
`RealtimeService` for the realtime dashboard.
"""

from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.models.enums import LedgerTransactionType, PaymentStatus
from app.repositories.escrow_repository import EscrowRepository
from app.repositories.ledger_repository import FinancialTransactionRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.payout_repository import PayoutRepository
from app.repositories.refund_repository import RefundRepository
from app.schemas.ledger import AdminFinanceDashboardRead


class FinanceDashboardService:
    def __init__(self, db: Session):
        self.db = db
        self.ledger = FinancialTransactionRepository(db)
        self.payments = PaymentRepository(db)
        self.payouts = PayoutRepository(db)
        self.refunds = RefundRepository(db)
        self.escrows = EscrowRepository(db)

    def dashboard(
        self, *, date_from: date | None = None, date_to: date | None = None
    ) -> AdminFinanceDashboardRead:
        since = datetime.combine(date_from, time.min) if date_from else None
        until = datetime.combine(date_to, time.max) if date_to else None

        buyer_payment_total = self.ledger.sum_by_type(
            LedgerTransactionType.BUYER_PAYMENT, date_from=since, date_to=until
        )
        commission_total = self.ledger.sum_by_type(
            LedgerTransactionType.PLATFORM_COMMISSION, date_from=since, date_to=until
        )
        farmer_earnings = self.ledger.sum_by_type(
            LedgerTransactionType.FARMER_EARNING, date_from=since, date_to=until
        )
        driver_earnings = self.ledger.sum_by_type(
            LedgerTransactionType.DRIVER_EARNING, date_from=since, date_to=until
        )
        refund_total = self.ledger.sum_by_type(
            LedgerTransactionType.REFUND, date_from=since, date_to=until
        )
        pending_payouts, completed_payouts = self.payouts.sum_pending_and_completed()
        _, failed_count = self.payments.list_paginated(
            status=PaymentStatus.FAILED, date_from=date_from, date_to=date_to, page=1, page_size=1
        )
        # Phase 18 spec §93 — how much farmer money the platform is
        # currently holding in escrow (HELD/RELEASE_PENDING/DISPUTED), not
        # yet in the farmer's available balance. A liability/pass-through
        # figure, not date-range-scoped like the rest of this dashboard
        # (an escrow's current status has no "as of X date" snapshot).
        pending_escrow = self.escrows.sum_held_and_pending()

        return AdminFinanceDashboardRead(
            # GMV (spec §45) — total transaction value net of refunds. Spec
            # allows showing delivery fee separately rather than folding it
            # in; this dashboard reports the simpler combined figure (total
            # buyer payment value) since that's what the ledger's
            # BUYER_PAYMENT entries directly represent, without needing a
            # metadata-filtered query to isolate the product-only subtotal.
            gmv=float(buyer_payment_total - refund_total),
            # Revenue (spec §46) — commission (both legs) net of refunds.
            # Kept for backward compatibility with existing dashboard
            # consumers; identical to `net_revenue` below (no other
            # platform-side deduction — e.g. payment-processing fees — is
            # modeled in this MVP, so the two figures coincide today).
            platform_revenue=float(commission_total - refund_total),
            farmer_earnings=float(farmer_earnings),
            driver_earnings=float(driver_earnings),
            pending_payouts=float(pending_payouts),
            completed_payouts=float(completed_payouts),
            total_refunds=float(refund_total),
            failed_payments=failed_count,
            pending_escrow=float(pending_escrow),
            commission_total=float(commission_total),
            net_revenue=float(commission_total - refund_total),
        )

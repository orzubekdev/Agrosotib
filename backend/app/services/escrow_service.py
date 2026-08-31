"""Escrow (Phase 18 spec §27-30, §89) — a real hold layer on top of the
pre-existing pending/available wallet mechanic (Phase 10):
`Wallet.pending_balance` still means "earned but not yet withdrawable,"
this service is what actually *gates* the pending -> available move, with
a real configurable hold delay (`escrow_release_delay_hours`, 0 preserves
the exact pre-Phase-18 instant-release behavior) and a dispute-blocks-
release path, neither of which existed before this phase.

Scoped to the farmer's leg of an order's revenue (the direct buyer-
payment-derived share) — driver delivery-fee earnings keep their existing
Phase 8/16 release-on-delivery-completion behavior unchanged. Holding
driver pay in escrow too is a reasonable future enhancement, not built
here: see docs/database.md's Phase 18 section for the full reasoning.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import EscrowNotFoundError, EscrowNotReleasableError
from app.models.enums import EscrowStatus, LedgerTransactionType, WalletOwnerType
from app.models.escrow import Escrow
from app.models.order import Order
from app.models.payment import Payment
from app.repositories.escrow_repository import EscrowRepository
from app.repositories.ledger_repository import FinancialTransactionRepository
from app.repositories.payment_repository import PaymentRepository
from app.services.commission_service import CommissionService
from app.services.event_service import EventService
from app.services.wallet_service import WalletService

_RELEASABLE = (EscrowStatus.HELD, EscrowStatus.RELEASE_PENDING)


class EscrowService:
    def __init__(self, db: Session):
        self.db = db
        self.escrows = EscrowRepository(db)
        self.ledger_transactions = FinancialTransactionRepository(db)
        self.payments = PaymentRepository(db)
        self.wallets = WalletService(db)
        self.commission = CommissionService()
        self.events = EventService(db)

    def create_for_payment(self, payment: Payment) -> Escrow:
        """Called the instant a payment succeeds (spec §27: "buyer
        tomonidan to'langanda darhol farmerga o'tkazilmasin — avval ESCROW
        holatida tursin")."""
        escrow = Escrow(
            order_id=payment.order_id,
            payment_id=payment.id,
            amount=payment.amount,
            currency=payment.currency,
        )
        self.db.add(escrow)
        self.db.flush()
        self.events.emit_user_event(
            event_type="ESCROW_HELD",
            user_id=payment.buyer.user_id,
            payload={"order_id": str(payment.order_id), "amount": float(payment.amount)},
        )
        return escrow

    def _farmer_earning_amount(self, order: Order) -> Decimal:
        """Spec §42 — uses the rate frozen on the order's payment, not
        today's flat/rule rate, so the amount released here always matches
        what `PaymentService._post_to_ledger` credited to pending_balance."""
        payment = self.payments.get_by_order(order.id)
        rate = payment.commission_rate_snapshot if payment else None
        return CommissionService.snapshot_or_default(rate).farmer_payout(
            Decimal(str(order.subtotal))
        )

    def _has_pending_farmer_earning(self, order: Order) -> bool:
        entries = self.ledger_transactions.list_by_reference(
            reference_type="order", reference_id=order.id
        )
        return any(e.type == LedgerTransactionType.FARMER_EARNING for e in entries)

    def start_release(self, order: Order) -> Escrow | None:
        """Called when the order transitions to COMPLETED (spec §31,
        §89). Order legitimately has no escrow (e.g. a test fixture or
        legacy order that never went through `PaymentService.pay()`) —
        that's a no-op, same guard philosophy as the pre-Phase-18
        `_has_pending_farmer_earning` check this replaces."""
        escrow = self.escrows.get_by_order(order.id)
        if escrow is None or escrow.status not in _RELEASABLE:
            return escrow

        settings = get_settings()
        if settings.escrow_release_delay_hours <= 0:
            self._release_funds(order, escrow)
        else:
            escrow.status = EscrowStatus.RELEASE_PENDING
            escrow.release_at = datetime.now(UTC) + timedelta(
                hours=settings.escrow_release_delay_hours
            )
            self.db.flush()
        return escrow

    def _release_funds(self, order: Order, escrow: Escrow) -> None:
        if self._has_pending_farmer_earning(order):
            amount = self._farmer_earning_amount(order)
            self.wallets.move_pending_to_available(
                WalletOwnerType.FARMER,
                order.farmer_id,
                amount,
                description=f"Escrow released for {order.order_number}",
            )
        escrow.status = EscrowStatus.RELEASED
        escrow.released_at = datetime.now(UTC)
        self.db.flush()
        self.events.emit_user_event(
            event_type="ESCROW_RELEASED",
            user_id=order.farmer.user_id,
            payload={"order_id": str(order.id), "amount": float(escrow.amount)},
        )

    def release_now(self, order: Order) -> Escrow:
        """Admin manual release / dispute RELEASE_FUNDS resolution (spec
        §60) — releases regardless of `release_at` still being in the
        future. DISPUTED is accepted here (not in `_RELEASABLE`) because
        this *is* the admin action that resolves a dispute in the farmer's
        favor; any other terminal status (RELEASED/REFUNDED/PARTIALLY_
        REFUNDED) is rejected — nothing left to release."""
        escrow = self.escrows.get_by_order(order.id)
        if escrow is None:
            raise EscrowNotFoundError("No escrow for this order")
        if escrow.status not in (*_RELEASABLE, EscrowStatus.DISPUTED):
            raise EscrowNotReleasableError(f"Escrow is {escrow.status}, not releasable")
        self._release_funds(order, escrow)
        return escrow

    def open_dispute_hold(self, order: Order) -> Escrow | None:
        """Spec §61 — opening a dispute freezes this order's escrow
        release. A no-op if the escrow already released before the
        dispute was opened (nothing left to hold — see the model
        docstring's note on this being an accepted MVP limitation)."""
        escrow = self.escrows.get_by_order(order.id)
        if escrow is None or escrow.status not in _RELEASABLE:
            return escrow
        escrow.status = EscrowStatus.DISPUTED
        self.db.flush()
        return escrow

    def lift_dispute_hold(self, order: Order) -> Escrow | None:
        """Dispute rejected/withdrawn with no fund action — escrow goes
        back to being releasable exactly as if the dispute had never
        opened."""
        escrow = self.escrows.get_by_order(order.id)
        if escrow is None or escrow.status != EscrowStatus.DISPUTED:
            return escrow
        settings = get_settings()
        if settings.escrow_release_delay_hours <= 0:
            self._release_funds(order, escrow)
        else:
            escrow.status = EscrowStatus.RELEASE_PENDING
            self.db.flush()
        return escrow

    def mark_refunded(self, order: Order, *, full: bool) -> Escrow | None:
        """Called by `RefundService` once a refund against this order's
        payment actually processes — the escrowed amount (or its
        remaining held portion) is no longer releasable to the farmer. A
        no-op if the escrow already RELEASED (funds already moved to the
        farmer's available balance before the refund landed) — that money
        is a post-completion clawback gap the platform absorbs, same as
        `RefundService._process`'s existing farmer-clawback comment; this
        just avoids mislabeling an already-paid-out escrow as refunded."""
        escrow = self.escrows.get_by_order(order.id)
        if escrow is None or escrow.status == EscrowStatus.RELEASED:
            return escrow
        escrow.status = EscrowStatus.REFUNDED if full else EscrowStatus.PARTIALLY_REFUNDED
        self.db.flush()
        return escrow

    def sweep_due_releases(self, *, limit: int = 200) -> int:
        """`jobs.escrow_release` (spec §89) — releases every RELEASE_
        PENDING escrow whose hold window has elapsed. DISPUTED escrows
        are never in RELEASE_PENDING (opening a dispute always moves out
        of it), so this never accidentally releases a disputed order."""
        due = self.escrows.list_due_for_release(before=datetime.now(UTC), limit=limit)
        released = 0
        for escrow in due:
            order = escrow.order
            self._release_funds(order, escrow)
            released += 1
        return released

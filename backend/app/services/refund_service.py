"""Buyer refund request -> admin review -> provider refund (Phase 10 spec
§32-36). Amounts are always validated against the payment's remaining
refundable balance — a single request or the cumulative total across every
refund already made for one payment can never exceed what the buyer
actually paid (spec §36).
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import (
    InvalidRefundAmountError,
    PaymentNotFoundError,
    RefundAmountExceedsPaidError,
    RefundNotApprovableError,
    RefundNotFoundError,
)
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    LedgerTransactionType,
    NotificationType,
    OrderStatus,
    PaymentStatus,
    RefundReason,
    RefundStatus,
    RefundType,
    WalletOwnerType,
)
from app.models.financial_audit_log import FinancialAuditLog
from app.models.order import Order
from app.models.payment import Payment
from app.models.refund import Refund
from app.repositories.ledger_repository import FinancialAuditLogRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.refund_repository import RefundRepository
from app.services.analytics_event_service import AnalyticsEventService
from app.services.commission_service import CommissionService
from app.services.escrow_service import EscrowService
from app.services.event_service import EventService
from app.services.ledger_service import LedgerService, account_for
from app.services.notification_service import NotificationService
from app.services.payment_provider import MockPaymentProvider, PaymentProvider
from app.services.wallet_service import WalletService


class RefundService:
    def __init__(self, db: Session, provider: PaymentProvider | None = None):
        self.db = db
        self.provider = provider or MockPaymentProvider()
        self.refunds = RefundRepository(db)
        self.payments = PaymentRepository(db)
        self.orders = OrderRepository(db)
        self.ledger = LedgerService(db)
        self.wallets = WalletService(db)
        self.escrows = EscrowService(db)
        self.notifications = NotificationService(db)
        self.audit = FinancialAuditLogRepository(db)
        self.commission = CommissionService()
        self.events = EventService(db)
        self.analytics = AnalyticsEventService(db)

    def _remaining_refundable(self, payment: Payment) -> Decimal:
        already = Decimal(str(self.refunds.sum_refunded_for_payment(payment.id)))
        in_flight = Decimal(str(self.refunds.sum_in_flight_for_payment(payment.id)))
        return Decimal(str(payment.amount)) - already - in_flight

    def _audit(
        self,
        action: str,
        reference_id: uuid.UUID,
        *,
        performed_by: uuid.UUID | None,
        amount: Decimal | None = None,
        currency: str = "UZS",
        metadata: dict | None = None,
    ) -> None:
        self.audit.create(
            FinancialAuditLog(
                action=action,
                reference_type="refund",
                reference_id=reference_id,
                performed_by_user_id=performed_by,
                amount=amount,
                currency=currency,
                log_metadata=metadata,
            )
        )

    def request_refund(
        self,
        buyer,
        order: Order,
        *,
        reason: RefundReason,
        amount: Decimal | None = None,
        order_item_id: uuid.UUID | None = None,
        note: str | None = None,
    ) -> Refund:
        payment = self.payments.get_by_order(order.id)
        if payment is None or payment.status not in (
            PaymentStatus.PAID,
            PaymentStatus.PARTIALLY_REFUNDED,
        ):
            raise PaymentNotFoundError("No paid payment found for this order")

        remaining = self._remaining_refundable(payment)
        refund_amount = amount if amount is not None else remaining
        if refund_amount <= 0:
            raise InvalidRefundAmountError("Refund amount must be positive")
        if refund_amount > remaining:
            raise RefundAmountExceedsPaidError(
                "Refund amount exceeds the payment's remaining refundable balance"
            )

        refund = Refund(
            order_id=order.id,
            payment_id=payment.id,
            buyer_id=buyer.id,
            order_item_id=order_item_id,
            type=RefundType.FULL_REFUND if amount is None else RefundType.PARTIAL_REFUND,
            reason=reason,
            amount=refund_amount,
            status=RefundStatus.REFUND_PENDING,
            requested_by_user_id=buyer.user_id,
            admin_note=note,
        )
        self.refunds.create(refund)
        self._audit("REFUND_REQUESTED", refund.id, performed_by=buyer.user_id, amount=refund_amount)
        self.analytics.track(
            AnalyticsEventType.REFUND_CREATED,
            actor_type=AnalyticsActorType.BUYER,
            entity_type=AnalyticsEntityType.REFUND,
            user_id=buyer.user_id,
            entity_id=refund.id,
        )
        payment.status = PaymentStatus.REFUND_PENDING
        self.notifications.create(
            buyer.user_id,
            NotificationType.REFUND_REQUESTED,
            "Qaytarish so'rovi yuborildi",
            f"{order.order_number} uchun qaytarish so'rovingiz ko'rib chiqilmoqda",
        )
        self.events.emit_user_event(
            event_type="REFUND_CREATED",
            user_id=buyer.user_id,
            payload={"refund_id": str(refund.id), "order_id": str(order.id)},
            durable=False,
        )
        self.db.commit()
        return refund

    def auto_request_full_refund(
        self, order: Order, *, reason: RefundReason = RefundReason.BUYER_REQUEST
    ) -> Refund | None:
        """Called by `OrderService.cancel_order()` when a buyer cancels an
        order that was already paid — automatically opens a
        `REFUND_PENDING` request (still admin-approval-gated, spec §32) so
        the refund shows up in the admin queue without the buyer needing a
        second explicit action. Returns None if the order was never paid
        (nothing to refund)."""
        payment = self.payments.get_by_order(order.id)
        if payment is None or payment.status != PaymentStatus.PAID:
            return None
        from app.models.buyer import BuyerProfile

        buyer = self.db.get(BuyerProfile, order.buyer_id)
        return self.request_refund(buyer, order, reason=reason, note="Auto-created on cancellation")

    def _get(self, refund_id: uuid.UUID) -> Refund:
        refund = self.refunds.get(refund_id)
        if refund is None:
            raise RefundNotFoundError("Refund not found")
        return refund

    def admin_reject(self, admin_user_id: uuid.UUID, refund_id: uuid.UUID, note: str) -> Refund:
        refund = self._get(refund_id)
        if refund.status != RefundStatus.REFUND_PENDING:
            raise RefundNotApprovableError(f"Refund is {refund.status}, not REFUND_PENDING")

        refund.status = RefundStatus.REJECTED
        refund.reviewed_by_admin_id = admin_user_id
        refund.reviewed_at = datetime.now(UTC)
        refund.admin_note = note

        payment = self.payments.get(refund.payment_id)
        if payment is not None and self._remaining_refundable(payment) == Decimal(
            str(payment.amount)
        ):
            payment.status = PaymentStatus.PAID

        self._audit("REFUND_REJECTED", refund.id, performed_by=admin_user_id)
        self.db.commit()
        return refund

    def admin_approve(self, admin_user_id: uuid.UUID, refund_id: uuid.UUID) -> Refund:
        """Approval immediately triggers processing (spec §33's flow has no
        separate "approved but not yet sent to the provider" waiting room
        for this MVP — a real deployment might batch these)."""
        refund = self._get(refund_id)
        if refund.status != RefundStatus.REFUND_PENDING:
            raise RefundNotApprovableError(f"Refund is {refund.status}, not REFUND_PENDING")

        refund.status = RefundStatus.APPROVED
        refund.reviewed_by_admin_id = admin_user_id
        refund.reviewed_at = datetime.now(UTC)
        self._audit("REFUND_APPROVED", refund.id, performed_by=admin_user_id, amount=refund.amount)
        self.db.commit()

        return self._process(refund)

    def _process(self, refund: Refund) -> Refund:
        refund.status = RefundStatus.PROCESSING
        self.db.commit()

        payment = self.payments.get(refund.payment_id)
        result = self.provider.refund_payment(payment, float(refund.amount))

        if not result.success:
            refund.status = RefundStatus.FAILED
            self._audit("REFUND_FAILED", refund.id, performed_by=None, amount=refund.amount)
            order = self.orders.get(refund.order_id)
            self.notifications.create(
                refund.requested_by_user_id,
                NotificationType.REFUND_FAILED,
                "Qaytarish amalga oshmadi",
                f"{order.order_number if order else ''} uchun qaytarish muvaffaqiyatsiz tugadi",
            )
            self.db.commit()
            return refund

        now = datetime.now(UTC)
        refund.status = RefundStatus.REFUNDED
        refund.refunded_at = now
        refund.provider_refund_id = result.provider_payment_id
        self.analytics.track(
            AnalyticsEventType.REFUND_COMPLETED,
            actor_type=AnalyticsActorType.SYSTEM,
            entity_type=AnalyticsEntityType.REFUND,
            user_id=refund.requested_by_user_id,
            entity_id=refund.id,
        )

        payment.refunded_amount = Decimal(str(payment.refunded_amount)) + refund.amount
        payment.status = (
            PaymentStatus.REFUNDED
            if payment.refunded_amount >= Decimal(str(payment.amount))
            else PaymentStatus.PARTIALLY_REFUNDED
        )

        order = self.orders.get(refund.order_id)
        entry = self.ledger.record(
            type=LedgerTransactionType.REFUND,
            reference_type="order",
            reference_id=refund.order_id,
            from_account=account_for("PLATFORM"),
            to_account=account_for("BUYER", refund.buyer_id),
            amount=refund.amount,
            metadata={"refund_id": str(refund.id), "payment_id": str(payment.id)},
        )

        # Claw back the farmer's earning for this order proportionally —
        # only while it's still PENDING (order not yet COMPLETED). Once an
        # order has completed the farmer's cut is already AVAILABLE (and
        # may already be paid out); clawing that back is a real-world
        # collections problem this MVP deliberately doesn't solve (spec
        # §70 scope), so a post-completion refund is absorbed by the
        # platform instead of reversing the farmer's wallet.
        if order is not None and order.status not in (
            OrderStatus.COMPLETED,
            OrderStatus.CANCELLED,
        ):
            proportion = refund.amount / Decimal(str(payment.amount))
            # Spec §42 — the rate frozen on this payment, not today's flat/
            # rule rate, so the clawback matches what was actually credited.
            commission_service = CommissionService.snapshot_or_default(
                payment.commission_rate_snapshot
            )
            farmer_share = (
                commission_service.farmer_payout(Decimal(str(order.subtotal))) * proportion
            )
            self.wallets.reverse_pending(
                WalletOwnerType.FARMER,
                order.farmer_id,
                farmer_share.quantize(Decimal("0.01")),
                financial_transaction_id=entry.id,
                description=f"Refund clawback for {order.order_number}",
            )

        if order is not None:
            self.escrows.mark_refunded(order, full=payment.status == PaymentStatus.REFUNDED)

        self._audit("REFUND_COMPLETED", refund.id, performed_by=None, amount=refund.amount)
        self.notifications.create(
            payment.buyer.user_id,
            NotificationType.REFUND_COMPLETED,
            "Qaytarish amalga oshirildi",
            f"{order.order_number if order else ''}: {refund.amount} {refund.currency} qaytarildi",
        )
        self.events.emit_user_event(
            event_type="REFUND_COMPLETED",
            user_id=payment.buyer.user_id,
            payload={"refund_id": str(refund.id), "order_id": str(refund.order_id)},
            durable=False,
        )
        self.db.commit()
        return refund

    def get_owned(self, buyer, refund_id: uuid.UUID) -> Refund:
        refund = self.refunds.get_owned_by_buyer(refund_id, buyer.id)
        if refund is None:
            raise RefundNotFoundError("Refund not found")
        return refund

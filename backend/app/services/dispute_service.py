"""Payment dispute (Phase 18 spec §57-61) — buyer-initiated escalation on a
paid order, distinct from the delivery-quality `Complaint` (Phase 13) and
the buyer-self-service `Refund` (Phase 10) flows. Opening a dispute freezes
the order's escrow release (`EscrowService.open_dispute_hold`); resolving
one either releases the hold, or drives the refund through the existing
`RefundService` — whose `_process()` already marks the escrow REFUNDED/
PARTIALLY_REFUNDED as a side effect, so this service never touches wallet
balances directly.
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import (
    DisputeAlreadyOpenError,
    DisputeAlreadyResolvedError,
    DisputeNotFoundError,
    DisputeRefundFailedError,
)
from app.models.dispute import Dispute
from app.models.enums import (
    DisputeReason,
    DisputeResolutionAction,
    DisputeStatus,
    NotificationType,
    RefundReason,
    RefundStatus,
)
from app.models.order import Order
from app.repositories.dispute_repository import DisputeRepository
from app.repositories.payment_repository import PaymentRepository
from app.services.escrow_service import EscrowService
from app.services.notification_service import NotificationService
from app.services.refund_service import RefundService


class DisputeService:
    def __init__(self, db: Session):
        self.db = db
        self.disputes = DisputeRepository(db)
        self.payments = PaymentRepository(db)
        self.escrows = EscrowService(db)
        self.refunds = RefundService(db)
        self.notifications = NotificationService(db)

    def open(
        self,
        order: Order,
        *,
        opened_by_user_id: uuid.UUID,
        reason: DisputeReason,
        description: str | None = None,
    ) -> Dispute:
        if self.disputes.get_open_for_order(order.id) is not None:
            raise DisputeAlreadyOpenError("An open dispute already exists for this order")

        payment = self.payments.get_by_order(order.id)
        dispute = Dispute(
            order_id=order.id,
            payment_id=payment.id if payment else None,
            opened_by_user_id=opened_by_user_id,
            reason=reason,
            description=description,
        )
        self.disputes.create(dispute)
        self.db.flush()
        self.escrows.open_dispute_hold(order)
        self.notifications.create(
            opened_by_user_id,
            NotificationType.DISPUTE_OPENED,
            "Nizo ochildi",
            f"Buyurtma {order.order_number} bo'yicha nizoyingiz ko'rib chiqilmoqda",
        )
        self.db.commit()
        return dispute

    def _get(self, dispute_id: uuid.UUID) -> Dispute:
        dispute = self.disputes.get(dispute_id)
        if dispute is None:
            raise DisputeNotFoundError("Dispute not found")
        return dispute

    def get_owned(self, user_id: uuid.UUID, dispute_id: uuid.UUID) -> Dispute:
        dispute = self._get(dispute_id)
        if dispute.opened_by_user_id != user_id:
            raise DisputeNotFoundError("Dispute not found")
        return dispute

    def admin_resolve(
        self,
        admin_user_id: uuid.UUID,
        dispute_id: uuid.UUID,
        *,
        action: DisputeResolutionAction,
        note: str,
        amount: Decimal | None = None,
    ) -> Dispute:
        dispute = self._get(dispute_id)
        if dispute.status not in (DisputeStatus.OPEN, DisputeStatus.UNDER_REVIEW):
            raise DisputeAlreadyResolvedError(f"Dispute is {dispute.status}, not open")

        order = dispute.order
        if action == DisputeResolutionAction.REJECT:
            self.escrows.lift_dispute_hold(order)
            dispute.status = DisputeStatus.REJECTED
        elif action == DisputeResolutionAction.RELEASE_FUNDS:
            self.escrows.release_now(order)
            dispute.status = DisputeStatus.RESOLVED
        else:
            buyer = dispute.opened_by.buyer_profile
            refund_amount = amount if action == DisputeResolutionAction.PARTIAL_REFUND else None
            refund = self.refunds.request_refund(
                buyer,
                order,
                reason=RefundReason.ADMIN_ADJUSTMENT,
                amount=refund_amount,
                note=f"Dispute resolution: {note}",
            )
            refund = self.refunds.admin_approve(admin_user_id, refund.id)
            if refund.status != RefundStatus.REFUNDED:
                raise DisputeRefundFailedError("Refund could not be processed; dispute left open")
            dispute.status = (
                DisputeStatus.REFUNDED
                if action == DisputeResolutionAction.FULL_REFUND
                else DisputeStatus.PARTIALLY_REFUNDED
            )

        dispute.resolution_action = action
        dispute.resolution_note = note
        dispute.resolved_by_admin_id = admin_user_id
        dispute.resolved_at = datetime.now(UTC)
        self.notifications.create(
            dispute.opened_by_user_id,
            NotificationType.DISPUTE_RESOLVED,
            "Nizo hal qilindi",
            f"Buyurtma {order.order_number} bo'yicha nizoyingiz hal qilindi",
        )
        self.db.commit()
        return dispute

import uuid
from datetime import date

from sqlalchemy import func, select

from app.models.enums import RefundStatus
from app.models.refund import Refund
from app.repositories.base import BaseRepository


class RefundRepository(BaseRepository[Refund]):
    model = Refund

    def get_owned_by_buyer(self, refund_id: uuid.UUID, buyer_id: uuid.UUID) -> Refund | None:
        return self.db.scalars(
            select(Refund).where(Refund.id == refund_id, Refund.buyer_id == buyer_id)
        ).first()

    def list_by_payment(self, payment_id: uuid.UUID) -> list[Refund]:
        return list(self.db.scalars(select(Refund).where(Refund.payment_id == payment_id)))

    def sum_refunded_for_payment(self, payment_id: uuid.UUID) -> float:
        """Cumulative REFUNDED amount for one payment (spec §36) — the
        running total any new refund request/approval is validated against,
        alongside any still-PENDING/APPROVED/PROCESSING request that hasn't
        landed yet (counted separately by the caller to avoid double-
        committing the same money to two in-flight refunds)."""
        stmt = select(func.coalesce(func.sum(Refund.amount), 0)).where(
            Refund.payment_id == payment_id, Refund.status == RefundStatus.REFUNDED
        )
        return self.db.scalar(stmt) or 0

    def sum_in_flight_for_payment(self, payment_id: uuid.UUID) -> float:
        stmt = select(func.coalesce(func.sum(Refund.amount), 0)).where(
            Refund.payment_id == payment_id,
            Refund.status.in_(
                (RefundStatus.REFUND_PENDING, RefundStatus.APPROVED, RefundStatus.PROCESSING)
            ),
        )
        return self.db.scalar(stmt) or 0

    def list_for_buyer_paginated(
        self, buyer_id: uuid.UUID, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[Refund], int]:
        base = select(Refund).where(Refund.buyer_id == buyer_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Refund.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_paginated(
        self,
        *,
        status: RefundStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Refund], int]:
        base = select(Refund)
        if status is not None:
            base = base.where(Refund.status == status)
        if date_from is not None:
            base = base.where(Refund.created_at >= date_from)
        if date_to is not None:
            base = base.where(Refund.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Refund.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def count_by_status(self, status: RefundStatus) -> int:
        return (
            self.db.scalar(select(func.count()).select_from(Refund).where(Refund.status == status))
            or 0
        )

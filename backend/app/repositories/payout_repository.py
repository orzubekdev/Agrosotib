import uuid
from datetime import date

from sqlalchemy import func, select

from app.models.enums import PayoutStatus, WalletOwnerType
from app.models.payout import Payout
from app.repositories.base import BaseRepository


class PayoutRepository(BaseRepository[Payout]):
    model = Payout

    def get_owned(self, payout_id: uuid.UUID, owner_id: uuid.UUID) -> Payout | None:
        return self.db.scalars(
            select(Payout).where(Payout.id == payout_id, Payout.owner_id == owner_id)
        ).first()

    def list_for_owner_paginated(
        self,
        owner_type: WalletOwnerType,
        owner_id: uuid.UUID,
        *,
        status: PayoutStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Payout], int]:
        base = select(Payout).where(Payout.owner_type == owner_type, Payout.owner_id == owner_id)
        if status is not None:
            base = base.where(Payout.status == status)
        if date_from is not None:
            base = base.where(Payout.created_at >= date_from)
        if date_to is not None:
            base = base.where(Payout.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Payout.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_paginated(
        self,
        *,
        owner_type: WalletOwnerType | None = None,
        status: PayoutStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Payout], int]:
        base = select(Payout)
        if owner_type is not None:
            base = base.where(Payout.owner_type == owner_type)
        if status is not None:
            base = base.where(Payout.status == status)
        if date_from is not None:
            base = base.where(Payout.created_at >= date_from)
        if date_to is not None:
            base = base.where(Payout.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Payout.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def sum_pending_and_completed(self) -> tuple[float, float]:
        """Admin finance dashboard's "Pending payouts"/"Completed payouts"
        cards (spec §44)."""
        pending = (
            self.db.scalar(
                select(func.coalesce(func.sum(Payout.amount), 0)).where(
                    Payout.status.in_((PayoutStatus.PENDING, PayoutStatus.PROCESSING))
                )
            )
            or 0
        )
        completed = (
            self.db.scalar(
                select(func.coalesce(func.sum(Payout.amount), 0)).where(
                    Payout.status == PayoutStatus.COMPLETED
                )
            )
            or 0
        )
        return pending, completed

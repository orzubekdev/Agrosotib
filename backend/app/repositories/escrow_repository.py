import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models.enums import EscrowStatus
from app.models.escrow import Escrow
from app.repositories.base import BaseRepository


class EscrowRepository(BaseRepository[Escrow]):
    model = Escrow

    def list_paginated(
        self, *, status: EscrowStatus | None, page: int, page_size: int
    ) -> tuple[list[Escrow], int]:
        """Admin escrow list (Phase 19 spec §27, §117) — the visibility gap
        the Phase 18 survey flagged: `EscrowService` could create/release
        escrows but nothing let an admin actually see them."""
        base = select(Escrow)
        if status is not None:
            base = base.where(Escrow.status == status)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Escrow.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def get_by_order(self, order_id: uuid.UUID) -> Escrow | None:
        return self.db.scalars(select(Escrow).where(Escrow.order_id == order_id)).first()

    def get_by_payment(self, payment_id: uuid.UUID) -> Escrow | None:
        return self.db.scalars(select(Escrow).where(Escrow.payment_id == payment_id)).first()

    def list_due_for_release(self, *, before: datetime, limit: int = 200) -> list[Escrow]:
        """Escrows in RELEASE_PENDING whose hold window has elapsed — the
        input set for the scheduled `jobs.escrow_release` job (spec §89)."""
        stmt = (
            select(Escrow)
            .where(
                Escrow.status == EscrowStatus.RELEASE_PENDING,
                Escrow.release_at.is_not(None),
                Escrow.release_at <= before,
            )
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def sum_held_and_pending(self) -> float:
        """ "Pending escrow" for the admin finance dashboard (spec §93) —
        HELD + RELEASE_PENDING + DISPUTED amounts, i.e. money the platform
        is currently holding that hasn't reached a farmer's available
        balance yet."""
        held_statuses = (EscrowStatus.HELD, EscrowStatus.RELEASE_PENDING, EscrowStatus.DISPUTED)
        return (
            self.db.scalar(
                select(func.coalesce(func.sum(Escrow.amount), 0)).where(
                    Escrow.status.in_(held_statuses)
                )
            )
            or 0
        )

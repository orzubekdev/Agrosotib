import uuid

from sqlalchemy import func, select

from app.models.dispute import Dispute
from app.models.enums import DisputeStatus
from app.repositories.base import BaseRepository


class DisputeRepository(BaseRepository[Dispute]):
    model = Dispute

    def get_open_for_order(self, order_id: uuid.UUID) -> Dispute | None:
        return self.db.scalars(
            select(Dispute).where(
                Dispute.order_id == order_id,
                Dispute.status.in_((DisputeStatus.OPEN, DisputeStatus.UNDER_REVIEW)),
            )
        ).first()

    def list_for_buyer_paginated(
        self, buyer_user_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[Dispute], int]:
        base = select(Dispute).where(Dispute.opened_by_user_id == buyer_user_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Dispute.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_admin_paginated(
        self, *, status: DisputeStatus | None, page: int, page_size: int
    ) -> tuple[list[Dispute], int]:
        base = select(Dispute)
        if status is not None:
            base = base.where(Dispute.status == status)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Dispute.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

import uuid

from sqlalchemy import func, select

from app.models.recurring_order import RecurringOrder
from app.repositories.base import BaseRepository


class RecurringOrderRepository(BaseRepository[RecurringOrder]):
    model = RecurringOrder

    def list_for_buyer_paginated(
        self, buyer_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[RecurringOrder], int]:
        base = select(RecurringOrder).where(RecurringOrder.buyer_id == buyer_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(RecurringOrder.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

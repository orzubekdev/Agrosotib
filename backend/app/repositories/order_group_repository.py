import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.models.enums import OrderGroupStatus
from app.models.order import Order
from app.models.order_group import OrderGroup
from app.repositories.base import BaseRepository

_ORDERS_WITH_FARMER = selectinload(OrderGroup.orders).joinedload(Order.farmer)


class OrderGroupRepository(BaseRepository[OrderGroup]):
    model = OrderGroup

    def group_number_exists(self, group_number: str) -> bool:
        return (
            self.db.scalar(select(OrderGroup.id).where(OrderGroup.group_number == group_number))
            is not None
        )

    def get_by_idempotency_key(self, buyer_id: uuid.UUID, key: str) -> OrderGroup | None:
        return self.db.scalars(
            select(OrderGroup).where(
                OrderGroup.buyer_id == buyer_id, OrderGroup.idempotency_key == key
            )
        ).first()

    def get_owned(self, group_id: uuid.UUID, buyer_id: uuid.UUID) -> OrderGroup | None:
        return self.db.scalars(
            select(OrderGroup)
            .where(OrderGroup.id == group_id, OrderGroup.buyer_id == buyer_id)
            .options(_ORDERS_WITH_FARMER)
        ).first()

    def list_by_buyer_paginated(
        self,
        buyer_id: uuid.UUID,
        *,
        status: OrderGroupStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[OrderGroup], int]:
        base = select(OrderGroup).where(OrderGroup.buyer_id == buyer_id)
        if status is not None:
            base = base.where(OrderGroup.status == status)
        if date_from is not None:
            base = base.where(OrderGroup.created_at >= date_from)
        if date_to is not None:
            base = base.where(OrderGroup.created_at <= date_to)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.options(_ORDERS_WITH_FARMER)
                .order_by(OrderGroup.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

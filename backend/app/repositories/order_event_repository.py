import uuid
from datetime import datetime

from sqlalchemy import select, tuple_

from app.models.order_event import OrderEvent
from app.repositories.base import BaseRepository


class OrderEventRepository(BaseRepository[OrderEvent]):
    model = OrderEvent

    def list_for_order(
        self, order_id: uuid.UUID, *, after: datetime | None = None
    ) -> list[OrderEvent]:
        """Missed-event catch-up for one order (spec §55) — `after` is the
        timestamp of the last event the client already has."""
        stmt = select(OrderEvent).where(OrderEvent.order_id == order_id)
        if after is not None:
            stmt = stmt.where(OrderEvent.created_at > after)
        return list(self.db.scalars(stmt.order_by(OrderEvent.created_at)))

    def list_after_cursor(
        self, *, order_ids: list[uuid.UUID] | None, after_id: uuid.UUID | None, limit: int
    ) -> list[OrderEvent]:
        """Global cursor pagination (spec §56). `order_ids=None` means
        "no restriction" (admin); an empty list correctly yields nothing."""
        stmt = select(OrderEvent).order_by(OrderEvent.created_at, OrderEvent.id).limit(limit)
        if order_ids is not None:
            stmt = stmt.where(OrderEvent.order_id.in_(order_ids))
        if after_id is not None:
            cursor = self.db.get(OrderEvent, after_id)
            if cursor is not None:
                stmt = stmt.where(
                    tuple_(OrderEvent.created_at, OrderEvent.id)
                    > tuple_(cursor.created_at, cursor.id)
                )
        return list(self.db.scalars(stmt))

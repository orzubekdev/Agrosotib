import uuid
from datetime import datetime

from sqlalchemy import select, update

from app.models.enums import StockReservationStatus
from app.models.order import OrderItem
from app.models.stock_reservation import StockReservation
from app.repositories.base import BaseRepository


class StockReservationRepository(BaseRepository[StockReservation]):
    model = StockReservation

    def list_by_order_item_ids(self, order_item_ids: list[uuid.UUID]) -> list[StockReservation]:
        if not order_item_ids:
            return []
        return list(
            self.db.scalars(
                select(StockReservation).where(StockReservation.order_item_id.in_(order_item_ids))
            )
        )

    def mark_sold_for_order_items(self, order_item_ids: list[uuid.UUID]) -> None:
        """Payment succeeded — the hold becomes a real sale, no quantity
        change needed (it was already decremented at reservation time)."""
        if not order_item_ids:
            return
        self.db.execute(
            update(StockReservation)
            .where(
                StockReservation.order_item_id.in_(order_item_ids),
                StockReservation.status == StockReservationStatus.RESERVED,
            )
            .values(status=StockReservationStatus.SOLD)
        )

    def mark_released_for_order_items(self, order_item_ids: list[uuid.UUID]) -> None:
        """Order was cancelled/rejected — `OrderService._restock()` already
        put the quantity back, this just closes out the reservation record
        so the expiry worker doesn't also try to release it."""
        if not order_item_ids:
            return
        self.db.execute(
            update(StockReservation)
            .where(
                StockReservation.order_item_id.in_(order_item_ids),
                StockReservation.status == StockReservationStatus.RESERVED,
            )
            .values(status=StockReservationStatus.RELEASED)
        )

    def list_expired_still_reserved(
        self, *, now: datetime, limit: int = 200
    ) -> list[StockReservation]:
        """What the release worker acts on (Phase 12 spec §36-38) — a
        reservation whose order never got paid within the hold window. Joins
        to `order_items`/`orders` so the worker can check the order's own
        current status without a second round trip."""
        stmt = (
            select(StockReservation)
            .join(OrderItem, StockReservation.order_item_id == OrderItem.id)
            .where(
                StockReservation.status == StockReservationStatus.RESERVED,
                StockReservation.expires_at < now,
            )
            .order_by(StockReservation.expires_at.asc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

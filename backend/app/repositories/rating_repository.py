import uuid
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select

from app.models.rating import Rating
from app.repositories.base import BaseRepository


class RatingRepository(BaseRepository[Rating]):
    model = Rating

    def list_for_user(self, to_user_id: uuid.UUID) -> list[Rating]:
        return list(self.db.scalars(select(Rating).where(Rating.to_user_id == to_user_id)))

    def list_for_order_from(self, order_id: uuid.UUID, from_user_id: uuid.UUID) -> list[Rating]:
        return list(
            self.db.scalars(
                select(Rating).where(
                    Rating.order_id == order_id, Rating.from_user_id == from_user_id
                )
            )
        )

    def exists(self, order_id: uuid.UUID, from_user_id: uuid.UUID, to_user_id: uuid.UUID) -> bool:
        stmt = select(Rating.id).where(
            Rating.order_id == order_id,
            Rating.from_user_id == from_user_id,
            Rating.to_user_id == to_user_id,
        )
        return self.db.scalar(stmt) is not None

    def average_for_user(self, to_user_id: uuid.UUID) -> Decimal:
        avg = self.db.scalar(select(func.avg(Rating.rating)).where(Rating.to_user_id == to_user_id))
        if avg is None:
            return Decimal("0")
        return Decimal(str(avg)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

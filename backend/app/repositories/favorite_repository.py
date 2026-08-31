import uuid

from sqlalchemy import func, select

from app.models.favorite import Favorite
from app.repositories.base import BaseRepository


class FavoriteRepository(BaseRepository[Favorite]):
    model = Favorite

    def get_farmer_favorite(self, buyer_id: uuid.UUID, farmer_id: uuid.UUID) -> Favorite | None:
        return self.db.scalars(
            select(Favorite).where(Favorite.buyer_id == buyer_id, Favorite.farmer_id == farmer_id)
        ).first()

    def get_product_favorite(self, buyer_id: uuid.UUID, product_id: uuid.UUID) -> Favorite | None:
        return self.db.scalars(
            select(Favorite).where(Favorite.buyer_id == buyer_id, Favorite.product_id == product_id)
        ).first()

    def list_farmer_favorites(
        self, buyer_id: uuid.UUID, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[Favorite], int]:
        base = select(Favorite).where(
            Favorite.buyer_id == buyer_id, Favorite.farmer_id.is_not(None)
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Favorite.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_product_favorites(
        self, buyer_id: uuid.UUID, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[Favorite], int]:
        base = select(Favorite).where(
            Favorite.buyer_id == buyer_id, Favorite.product_id.is_not(None)
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Favorite.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def count_farmer_favorites(self, buyer_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Favorite)
            .where(Favorite.buyer_id == buyer_id, Favorite.farmer_id.is_not(None))
        )
        return self.db.scalar(stmt) or 0

    def count_product_favorites(self, buyer_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Favorite)
            .where(Favorite.buyer_id == buyer_id, Favorite.product_id.is_not(None))
        )
        return self.db.scalar(stmt) or 0

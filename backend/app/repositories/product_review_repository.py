import uuid

from sqlalchemy import func, select

from app.models.product_review import ProductReview
from app.repositories.base import BaseRepository


class ProductReviewRepository(BaseRepository[ProductReview]):
    model = ProductReview

    def get_by_order_item(self, order_item_id: uuid.UUID) -> ProductReview | None:
        return self.db.scalars(
            select(ProductReview).where(ProductReview.order_item_id == order_item_id)
        ).first()

    def list_by_product_paginated(
        self, product_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[ProductReview], int]:
        base = select(ProductReview).where(ProductReview.product_id == product_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(ProductReview.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def aggregate_for_product(self, product_id: uuid.UUID) -> tuple[float | None, int]:
        row = self.db.execute(
            select(func.avg(ProductReview.rating), func.count(ProductReview.id)).where(
                ProductReview.product_id == product_id
            )
        ).one()
        average, count = row[0], row[1] or 0
        return (float(average) if average is not None else None), count

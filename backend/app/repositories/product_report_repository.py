from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models.product_report import ProductReport
from app.repositories.base import BaseRepository


class ProductReportRepository(BaseRepository[ProductReport]):
    model = ProductReport

    def list_paginated(self, *, page: int, page_size: int) -> tuple[list[ProductReport], int]:
        base = select(ProductReport).options(joinedload(ProductReport.product))
        total = self.db.scalar(select(func.count()).select_from(ProductReport)) or 0
        items = list(
            self.db.scalars(
                base.order_by(ProductReport.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

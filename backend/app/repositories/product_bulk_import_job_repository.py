import uuid

from sqlalchemy import func, select

from app.models.product_bulk_import_job import ProductBulkImportJob
from app.repositories.base import BaseRepository


class ProductBulkImportJobRepository(BaseRepository[ProductBulkImportJob]):
    model = ProductBulkImportJob

    def list_for_farmer_paginated(
        self, farmer_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[ProductBulkImportJob], int]:
        base = select(ProductBulkImportJob).where(ProductBulkImportJob.farmer_id == farmer_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(ProductBulkImportJob.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

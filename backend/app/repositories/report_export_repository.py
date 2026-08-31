import uuid

from sqlalchemy import func, select

from app.models.report_export import ReportExport
from app.repositories.base import BaseRepository


class ReportExportRepository(BaseRepository[ReportExport]):
    model = ReportExport

    def list_paginated(
        self, *, admin_id: uuid.UUID | None = None, page: int, page_size: int
    ) -> tuple[list[ReportExport], int]:
        base = select(ReportExport)
        if admin_id is not None:
            base = base.where(ReportExport.admin_id == admin_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(ReportExport.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

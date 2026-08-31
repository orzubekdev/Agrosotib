from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models.message_report import MessageReport
from app.repositories.base import BaseRepository


class MessageReportRepository(BaseRepository[MessageReport]):
    model = MessageReport

    def list_paginated(self, *, page: int, page_size: int) -> tuple[list[MessageReport], int]:
        base = select(MessageReport).options(joinedload(MessageReport.message))
        total = self.db.scalar(select(func.count()).select_from(MessageReport)) or 0
        items = list(
            self.db.scalars(
                base.order_by(MessageReport.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

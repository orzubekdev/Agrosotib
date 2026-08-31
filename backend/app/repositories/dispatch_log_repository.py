import uuid

from sqlalchemy import func, select

from app.models.dispatch_log import DispatchLog
from app.repositories.base import BaseRepository


class DispatchLogRepository(BaseRepository[DispatchLog]):
    model = DispatchLog

    def list_for_delivery(self, delivery_request_id: uuid.UUID) -> list[DispatchLog]:
        stmt = (
            select(DispatchLog)
            .where(DispatchLog.delivery_request_id == delivery_request_id)
            .order_by(DispatchLog.created_at)
        )
        return list(self.db.scalars(stmt))

    def list_paginated(
        self, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[DispatchLog], int]:
        total = self.db.scalar(select(func.count()).select_from(DispatchLog)) or 0
        stmt = (
            select(DispatchLog)
            .order_by(DispatchLog.created_at.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return list(self.db.scalars(stmt)), total

import uuid
from datetime import datetime

from sqlalchemy import delete, func, select

from app.models.analytics_event import AnalyticsEvent
from app.repositories.base import BaseRepository


class AnalyticsEventRepository(BaseRepository[AnalyticsEvent]):
    model = AnalyticsEvent

    def get_by_event_id(self, event_id: str) -> AnalyticsEvent | None:
        return self.db.scalar(select(AnalyticsEvent).where(AnalyticsEvent.event_id == event_id))

    def count_since(self, event_type, since: datetime) -> int:
        stmt = select(func.count()).where(
            AnalyticsEvent.event_type == event_type, AnalyticsEvent.timestamp >= since
        )
        return self.db.scalar(stmt) or 0

    def purge_before(self, cutoff: datetime) -> int:
        """Raw analytics_events retention (spec §85) — aggregated daily/
        hourly metrics tables are never pruned, only this raw event log."""
        result = self.db.execute(delete(AnalyticsEvent).where(AnalyticsEvent.timestamp < cutoff))
        return result.rowcount or 0

    def list_paginated(
        self,
        *,
        event_type=None,
        entity_type=None,
        entity_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[AnalyticsEvent], int]:
        filters = []
        if event_type is not None:
            filters.append(AnalyticsEvent.event_type == event_type)
        if entity_type is not None:
            filters.append(AnalyticsEvent.entity_type == entity_type)
        if entity_id is not None:
            filters.append(AnalyticsEvent.entity_id == entity_id)
        count_stmt = select(func.count()).select_from(AnalyticsEvent).where(*filters)
        total = self.db.scalar(count_stmt) or 0
        stmt = (
            select(AnalyticsEvent)
            .where(*filters)
            .order_by(AnalyticsEvent.timestamp.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return list(self.db.scalars(stmt)), total

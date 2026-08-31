from datetime import datetime

from sqlalchemy import func, select

from app.models.announcement import Announcement
from app.repositories.base import BaseRepository


class AnnouncementRepository(BaseRepository[Announcement]):
    model = Announcement

    def list_paginated(self, *, page: int, page_size: int) -> tuple[list[Announcement], int]:
        base = select(Announcement)
        total = self.db.scalar(select(func.count()).select_from(Announcement)) or 0
        items = list(
            self.db.scalars(
                base.order_by(Announcement.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_due(self, *, now: datetime) -> list[Announcement]:
        """Input set for `scheduled_notification_job` (spec §68) — never
        sent, and either unscheduled (fire immediately) or past its
        `scheduled_at`, and not yet expired."""
        stmt = select(Announcement).where(
            Announcement.sent_at.is_(None),
            (Announcement.scheduled_at.is_(None)) | (Announcement.scheduled_at <= now),
            (Announcement.expires_at.is_(None)) | (Announcement.expires_at > now),
        )
        return list(self.db.scalars(stmt))

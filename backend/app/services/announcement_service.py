"""Admin-authored platform-wide announcements (Phase 14 spec §66-68) — the
actual fan-out is a background job (`send_notification_job`'s scheduled
sibling, `app/jobs/announcement_worker.py`), never inline in the request
that creates one (spec §63's "API requestni notification yuborish sabab
bloklama")."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import AnnouncementNotFoundError
from app.models.announcement import Announcement
from app.models.enums import AnnouncementTarget, NotificationType, UserRole
from app.repositories.announcement_repository import AnnouncementRepository
from app.repositories.user_repository import UserRepository
from app.schemas.announcement import AnnouncementCreate
from app.services.notification_service import NotificationService

_TARGET_ROLES: dict[AnnouncementTarget, tuple[UserRole, ...]] = {
    AnnouncementTarget.BUYERS: (UserRole.BUYER,),
    AnnouncementTarget.FARMERS: (UserRole.SELLER,),
    AnnouncementTarget.DRIVERS: (UserRole.DRIVER,),
    AnnouncementTarget.ALL: (UserRole.BUYER, UserRole.SELLER, UserRole.DRIVER),
}


class AnnouncementService:
    def __init__(self, db: Session):
        self.db = db
        self.announcements = AnnouncementRepository(db)
        self.users = UserRepository(db)
        self.notifications = NotificationService(db)

    def create(self, admin_id: uuid.UUID, payload: AnnouncementCreate) -> Announcement:
        announcement = Announcement(
            title=payload.title,
            body=payload.body,
            target=payload.target,
            scheduled_at=payload.scheduled_at,
            expires_at=payload.expires_at,
            created_by_admin_id=admin_id,
        )
        self.announcements.create(announcement)
        self.db.commit()
        return announcement

    def get(self, announcement_id: uuid.UUID) -> Announcement:
        announcement = self.announcements.get(announcement_id)
        if announcement is None:
            raise AnnouncementNotFoundError("Announcement not found")
        return announcement

    def list_paginated(self, *, page: int, page_size: int) -> tuple[list[Announcement], int]:
        return self.announcements.list_paginated(page=page, page_size=page_size)

    def send_due(self) -> list[Announcement]:
        """`scheduled_notification_job` (spec §68) — bulk-sends every due,
        not-yet-sent announcement to its target audience, respecting each
        recipient's own notification preferences (in-app + push, via
        `send_to_user`) and setting `sent_at` so a re-run never double-sends
        (idempotent sweep)."""
        now = datetime.now(UTC)
        due = self.announcements.list_due(now=now)
        for announcement in due:
            roles = _TARGET_ROLES[announcement.target]
            for role in roles:
                for user in self.users.list_active_by_role(role):
                    self.notifications.send_to_user(
                        user.id,
                        NotificationType.SYSTEM_ANNOUNCEMENT,
                        announcement.title,
                        announcement.body,
                        data={"announcement_id": str(announcement.id)},
                    )
            announcement.sent_at = now
        self.db.commit()
        return due

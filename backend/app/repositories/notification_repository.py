import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update

from app.models.enums import NotificationType
from app.models.notification import Notification
from app.models.notification_preference import NotificationPreference
from app.models.user_device import UserDevice
from app.repositories.base import BaseRepository


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    def get_owned(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> Notification | None:
        return self.db.scalars(
            select(Notification).where(
                Notification.id == notification_id, Notification.user_id == user_id
            )
        ).first()

    def list_for_user_paginated(
        self,
        user_id: uuid.UUID,
        *,
        is_read: bool | None = None,
        type: NotificationType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Notification], int]:
        base = select(Notification).where(Notification.user_id == user_id)
        if is_read is not None:
            base = base.where(Notification.is_read == is_read)
        if type is not None:
            base = base.where(Notification.type == type)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Notification.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_admin_paginated(
        self,
        *,
        type: NotificationType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Notification], int]:
        """Platform-wide notification feed (Phase 14 spec §96) — observability
        for admins, not scoped to one user."""
        base = select(Notification)
        if type is not None:
            base = base.where(Notification.type == type)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(Notification.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def unread_count(self, user_id: uuid.UUID) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            )
            or 0
        )

    def mark_all_read(self, user_id: uuid.UUID) -> int:
        result = self.db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True, read_at=datetime.now(UTC))
        )
        self.db.flush()
        return result.rowcount or 0


class NotificationPreferenceRepository(BaseRepository[NotificationPreference]):
    model = NotificationPreference

    def get_by_user_id(self, user_id: uuid.UUID) -> NotificationPreference | None:
        return self.db.scalars(
            select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        ).first()

    def get_or_create(self, user_id: uuid.UUID) -> NotificationPreference:
        existing = self.get_by_user_id(user_id)
        if existing is not None:
            return existing
        prefs = NotificationPreference(user_id=user_id)
        self.db.add(prefs)
        self.db.flush()
        return prefs


class UserDeviceRepository(BaseRepository[UserDevice]):
    model = UserDevice

    def get_by_user_and_token(self, user_id: uuid.UUID, device_token: str) -> UserDevice | None:
        return self.db.scalars(
            select(UserDevice).where(
                UserDevice.user_id == user_id, UserDevice.device_token == device_token
            )
        ).first()

    def get_owned(self, device_id: uuid.UUID, user_id: uuid.UUID) -> UserDevice | None:
        return self.db.scalars(
            select(UserDevice).where(UserDevice.id == device_id, UserDevice.user_id == user_id)
        ).first()

    def list_active_for_user(self, user_id: uuid.UUID) -> list[UserDevice]:
        return list(
            self.db.scalars(
                select(UserDevice).where(
                    UserDevice.user_id == user_id, UserDevice.is_active.is_(True)
                )
            )
        )

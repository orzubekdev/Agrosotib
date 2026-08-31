import uuid

from sqlalchemy import select

from app.models.enums import NotificationType
from app.models.notification_type_preference import NotificationTypePreference
from app.repositories.base import BaseRepository


class NotificationTypePreferenceRepository(BaseRepository[NotificationTypePreference]):
    model = NotificationTypePreference

    def get_for_type(
        self, user_id: uuid.UUID, notification_type: NotificationType
    ) -> NotificationTypePreference | None:
        stmt = select(NotificationTypePreference).where(
            NotificationTypePreference.user_id == user_id,
            NotificationTypePreference.notification_type == notification_type,
        )
        return self.db.scalars(stmt).first()

    def list_for_user(self, user_id: uuid.UUID) -> list[NotificationTypePreference]:
        return list(
            self.db.scalars(
                select(NotificationTypePreference).where(
                    NotificationTypePreference.user_id == user_id
                )
            )
        )

from sqlalchemy import select

from app.models.enums import Language, NotificationType
from app.models.notification_template import NotificationTemplate
from app.repositories.base import BaseRepository


class NotificationTemplateRepository(BaseRepository[NotificationTemplate]):
    model = NotificationTemplate

    def get_by_type_language(
        self, type_: NotificationType, language: Language
    ) -> NotificationTemplate | None:
        stmt = select(NotificationTemplate).where(
            NotificationTemplate.type == type_, NotificationTemplate.language == language
        )
        return self.db.scalars(stmt).first()

    def list_all(self) -> list[NotificationTemplate]:
        return list(self.db.scalars(select(NotificationTemplate)))

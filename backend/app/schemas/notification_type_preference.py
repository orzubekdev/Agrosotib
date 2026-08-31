from app.models.enums import NotificationType
from app.schemas.base import ORMBase


class NotificationTypePreferenceUpdate(ORMBase):
    """All fields optional-and-nullable — omitting a field, or sending it as
    null, means "inherit the global default" (docs/database.md §17.4)."""

    in_app_enabled: bool | None = None
    push_enabled: bool | None = None
    email_enabled: bool | None = None
    sms_enabled: bool | None = None


class NotificationTypePreferenceRead(ORMBase):
    notification_type: NotificationType
    in_app_enabled: bool | None
    push_enabled: bool | None
    email_enabled: bool | None
    sms_enabled: bool | None

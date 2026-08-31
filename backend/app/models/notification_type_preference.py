import uuid

from sqlalchemy import Boolean, Enum, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDMixin
from app.models.enums import NotificationType


class NotificationTypePreference(UUIDMixin, Base):
    """Per-(user, notification_type) channel override (Phase 14 spec §29-30)
    — layered on top of, not a replacement for, the existing
    `NotificationPreference` global channel toggle (Phase 9). A column left
    NULL here means "inherit the global default"; `push_enabled=False`
    means an explicit opt-out for this one type only. Rows are created
    lazily, only when a user actually overrides something — most users
    never have any row here at all, and everything falls back to the
    global toggle (docs/database.md §17.4)."""

    __tablename__ = "notification_type_preferences"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "notification_type", name="uq_notification_type_preferences_user_type"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    notification_type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType, name="notification_type"), nullable=False
    )
    in_app_enabled: Mapped[bool | None] = mapped_column(Boolean)
    push_enabled: Mapped[bool | None] = mapped_column(Boolean)
    email_enabled: Mapped[bool | None] = mapped_column(Boolean)
    sms_enabled: Mapped[bool | None] = mapped_column(Boolean)

    user: Mapped["User"] = relationship()

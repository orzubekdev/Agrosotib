from sqlalchemy import Enum, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import Language, NotificationType


class NotificationTemplate(UUIDMixin, TimestampMixin, Base):
    """Localized notification content (Phase 14 spec §69-71). `body` holds
    `{{variable}}` placeholders, rendered by `TemplateService.render()`
    with plain string substitution (no eval, no arbitrary expressions —
    spec §71's "template rendering xavfsiz bo'lsin"). `variables` documents
    the placeholder names a given template expects, for admin-UI hinting
    only — rendering doesn't validate against it.

    Seeded for the notification types this phase introduces or touches
    directly (NEW_CHAT_MESSAGE, SUPPORT_REPLY, SYSTEM_ANNOUNCEMENT,
    SECURITY_ALERT), UZ only. The ~30 other notification types already
    hardcode their UZ strings at dozens of existing call sites across
    Phase 7-13 — migrating every one of them onto this table is
    deliberately out of scope for this phase (a large, high-blast-radius
    refactor with no behavior change to justify the risk); see
    docs/database.md §17.6."""

    __tablename__ = "notification_templates"
    __table_args__ = (
        UniqueConstraint("type", "language", name="uq_notification_templates_type_language"),
    )

    type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType, name="notification_type"), nullable=False
    )
    language: Mapped[Language] = mapped_column(Enum(Language, name="language"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    variables: Mapped[list | None] = mapped_column(JSONB)

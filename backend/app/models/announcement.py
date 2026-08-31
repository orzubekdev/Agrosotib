import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import AnnouncementTarget


class Announcement(UUIDMixin, TimestampMixin, Base):
    """Admin-authored platform-wide notice (Phase 14 spec §66-68). `sent_at`
    is null until `scheduled_notification_job` actually fans it out (either
    immediately, if `scheduled_at` is null/past, or at the scheduled time) —
    this is also what makes the job's sweep idempotent (a re-run only picks
    up rows where `sent_at IS NULL`)."""

    __tablename__ = "announcements"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    target: Mapped[AnnouncementTarget] = mapped_column(
        Enum(AnnouncementTarget, name="announcement_target"), nullable=False
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL")
    )

    created_by: Mapped["AdminUser | None"] = relationship()

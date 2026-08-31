import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import EmailTokenPurpose


class EmailToken(UUIDMixin, Base):
    """One hashed-token table serving two unrelated flows (spec §73-74):
    marketplace-user email verification and AdminUser password reset —
    same shape (random token, SHA-256 hash stored, single-use, expiry),
    distinguished by `purpose`, exactly one of `user_id`/`admin_user_id`
    set (mirrors the `SupportTicketMessage.sender_user_id`/
    `sender_admin_id` idiom already used elsewhere in this codebase)."""

    __tablename__ = "email_tokens"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="CASCADE")
    )
    purpose: Mapped[EmailTokenPurpose] = mapped_column(
        Enum(EmailTokenPurpose, name="email_token_purpose"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User | None"] = relationship()
    admin_user: Mapped["AdminUser | None"] = relationship()

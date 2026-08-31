"""Message attachments (Phase 14 spec §16-19) — mirrors `ProductImage`'s
validated-upload pattern (content-type + magic-byte check, server-generated
filename) but stores files under a *non*-publicly-mounted directory and
serves them only through a signed, expiring URL
(`services/attachment_service.py`) rather than the plain `/media` static
mount product images use — chat attachments are private to the
conversation's participants, not public marketplace content."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class MessageAttachment(UUIDMixin, Base):
    __tablename__ = "message_attachments"

    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Server-generated storage filename (`{uuid4}.{ext}`) — never the
    # client's own filename, same rule as ProductImageService.
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    message: Mapped["Message"] = relationship(back_populates="attachments")

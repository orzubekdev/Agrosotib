import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class SupportTicketNote(UUIDMixin, Base):
    """Admin-only internal note on a ticket (Phase 14 spec §54-55) —
    deliberately its own table, never a flag on `Message`/`messages`. A
    boolean `is_internal` column on a row the ticket's own conversation
    already serializes to the user would only ever be as safe as every
    future query remembering to filter it out; a wholly separate table
    with no user-facing repository method at all makes the leak the spec
    explicitly forbids ("API responsega ham chiqmasin") structurally
    impossible rather than merely policy."""

    __tablename__ = "support_ticket_notes"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("support_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    admin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL")
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    ticket: Mapped["SupportTicket"] = relationship()
    admin: Mapped["AdminUser | None"] = relationship()

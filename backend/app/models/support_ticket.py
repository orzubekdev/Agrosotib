import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import SupportTicketCategory, SupportTicketPriority, SupportTicketStatus


class SupportTicket(UUIDMixin, TimestampMixin, Base):
    """Phase 14 spec §42-43 folds support messaging into the unified chat
    system: `conversation_id` points at a `type=SUPPORT` `Conversation`,
    and every reply (user or admin) is a `Message` row there —
    `SupportTicketMessage` (Phase 11) is retired in this migration (see
    docs/database.md §17.5). `conversation_id` is nullable only so a
    not-yet-migrated historical ticket (none exist pre-launch, but the
    column shape stays honest) could in principle lack one; every ticket
    created from this phase onward gets one at creation time."""

    __tablename__ = "support_tickets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Human-readable reference given to the user at creation time (spec
    # §50) — same `{PREFIX}-{uuid4().hex[:10].upper()}` shape as
    # order_number/group_number/transaction_number elsewhere in this
    # codebase, not the raw UUID `id`.
    ticket_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    category: Mapped[SupportTicketCategory] = mapped_column(
        Enum(SupportTicketCategory, name="support_ticket_category"), nullable=False
    )
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[SupportTicketPriority] = mapped_column(
        Enum(SupportTicketPriority, name="support_ticket_priority"),
        nullable=False,
        default=SupportTicketPriority.NORMAL,
        index=True,
    )
    status: Mapped[SupportTicketStatus] = mapped_column(
        Enum(SupportTicketStatus, name="support_ticket_status"),
        nullable=False,
        default=SupportTicketStatus.OPEN,
        index=True,
    )
    assigned_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL"), index=True
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL"), unique=True
    )
    # SLA (spec §48-49) — set at creation from
    # `support_sla_{priority}_minutes`; recomputed (shortened) whenever
    # `admin_set_priority` raises the priority. `escalated_at` is set once
    # by the SLA-sweep worker the first time `sla_due_at` is found past due
    # with no admin reply yet — a flag, not a timer of its own.
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship()
    assigned_admin: Mapped["AdminUser | None"] = relationship()
    conversation: Mapped["Conversation | None"] = relationship()

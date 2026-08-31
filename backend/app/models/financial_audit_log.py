import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class FinancialAuditLog(UUIDMixin, Base):
    """Who-did-what audit trail for every payment/refund/payout/wallet
    action (Phase 10 spec §50) — distinct from `admin_actions` (Phase 4+,
    general admin moderation log): this one also records system-initiated
    financial events (`performed_by_user_id IS NULL` = the system itself,
    e.g. a webhook-driven payment success), not just admin clicks.
    """

    __tablename__ = "financial_audit_logs"

    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    reference_type: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    performed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    amount: Mapped[float | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    log_metadata: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    performed_by: Mapped["User | None"] = relationship()

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin


class AuditLog(UUIDMixin, Base):
    """Append-only audit trail for the Phase 11 admin panel (spec §44-46) —
    distinct from the pre-existing, simpler `AdminAction` (Phase 4+, still
    used unchanged by farmer/driver/buyer verification) because this one
    carries `old_value`/`new_value`/`ip_address`/`user_agent` and is keyed to
    `admin_users` rather than `users`. Never updated or deleted — the
    repository exposes no such methods (spec §46), mirroring the
    `financial_transactions` immutability precedent from Phase 10.

    `admin_id` is nullable: a caller authenticated via the *legacy*
    `User(role=ADMIN)` bridge (no `AdminUser` profile — see
    `get_current_admin_principal`) has no `admin_users.id` to point at, so
    `performed_by_user_id` (nullable FK to `users.id`) is the fallback
    identity reference. At least one of the two is always set."""

    __tablename__ = "audit_logs"

    admin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL"), index=True
    )
    performed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    old_value: Mapped[dict | None] = mapped_column(JSONB)
    new_value: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    admin: Mapped["AdminUser | None"] = relationship()
    performed_by_user: Mapped["User | None"] = relationship()

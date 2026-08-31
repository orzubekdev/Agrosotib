import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import PayoutMethod, PayoutStatus, WalletOwnerType


class Payout(UUIDMixin, TimestampMixin, Base):
    """Farmer/driver withdrawal request (Phase 10 spec §38-41) — this is
    what Phase 18's spec calls a "withdrawal" (farmer/driver cashes out
    their own wallet); kept under its original Phase 10 name rather than
    renamed, to avoid an unnecessary model/table/API-breaking migration —
    see docs/database.md's Phase 18 section for the full naming note. MVP
    has no real bank rail — `PENDING`/`PROCESSING` rows just sit there
    until an admin marks them `COMPLETED`/`FAILED` (`destination` is
    free-text a farmer/driver types in, e.g. a masked card number — never
    validated against a real payment network here, spec §70 DON'T DO)."""

    __tablename__ = "payouts"
    __table_args__ = (CheckConstraint("amount > 0", name="payout_amount_positive"),)

    owner_type: Mapped[WalletOwnerType] = mapped_column(
        Enum(WalletOwnerType, name="wallet_owner_type"), nullable=False, index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    wallet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    destination: Mapped[str] = mapped_column(String(255), nullable=False)
    # Spec §70 — which bucket `destination` belongs to. Nullable: every
    # pre-Phase-18 row predates this column.
    method: Mapped[PayoutMethod | None] = mapped_column(Enum(PayoutMethod, name="payout_method"))
    status: Mapped[PayoutStatus] = mapped_column(
        Enum(PayoutStatus, name="payout_status"),
        nullable=False,
        default=PayoutStatus.PENDING,
        index=True,
    )
    failed_reason: Mapped[str | None] = mapped_column(String(255))
    # Spec §135 — failed-payout retry, capped by `payout_max_retries`.
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

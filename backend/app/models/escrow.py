import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import EscrowStatus


class Escrow(UUIDMixin, TimestampMixin, Base):
    """Spec §27-30 — a real hold on the buyer's product-payment proceeds,
    layered on top of the pre-existing pending/available wallet mechanic
    (Phase 10) rather than replacing it: `Wallet.pending_balance` still
    means "earned but not yet withdrawable," this table is what actually
    *gates* the pending -> available move (`EscrowService.start_release`),
    with a real configurable hold delay and a dispute-blocks-release path
    neither of which existed before this phase. Scoped to the farmer's
    leg of an order's revenue (the direct buyer-payment-derived share) —
    driver delivery-fee earnings keep their existing Phase 8/16
    release-on-delivery-completion behavior unchanged; see docs/
    database.md's Phase 18 section for why that scoping choice was made.
    """

    __tablename__ = "escrows"
    __table_args__ = (
        CheckConstraint("amount > 0", name="escrow_amount_positive"),
        UniqueConstraint("order_id", name="uq_escrows_order"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    status: Mapped[EscrowStatus] = mapped_column(
        Enum(EscrowStatus, name="escrow_status"),
        nullable=False,
        default=EscrowStatus.HELD,
        index=True,
    )
    # Set once the order completes — when a scheduled job should actually
    # release this escrow (spec §89: 0-72h configurable delay). NULL while
    # still HELD (order not completed yet) or once terminal (RELEASED/
    # REFUNDED/DISPUTED).
    release_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    order: Mapped["Order"] = relationship()
    payment: Mapped["Payment"] = relationship()

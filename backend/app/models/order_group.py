import uuid

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import OrderGroupStatus


class OrderGroup(UUIDMixin, TimestampMixin, Base):
    """One checkout, one or more `Order`s — a multi-farmer cart splits into
    one Order per farmer, all sharing an OrderGroup (Phase 7 spec §1)."""

    __tablename__ = "order_groups"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="subtotal_non_negative"),
        CheckConstraint("delivery_fee >= 0", name="delivery_fee_non_negative"),
        CheckConstraint("platform_fee >= 0", name="platform_fee_non_negative"),
        CheckConstraint("total_amount >= 0", name="total_amount_non_negative"),
        # NULL idempotency_key never collides with itself (standard partial
        # unique index behaviour) — only real client-supplied keys are deduped.
        UniqueConstraint("buyer_id", "idempotency_key", name="uq_order_groups_buyer_idempotency"),
    )

    buyer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("buyer_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    group_number: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    subtotal: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    delivery_fee: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    platform_fee: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    status: Mapped[OrderGroupStatus] = mapped_column(
        Enum(OrderGroupStatus, name="order_group_status"),
        nullable=False,
        default=OrderGroupStatus.PENDING,
        index=True,
    )
    # Idempotency-Key request header (Phase 7 spec §45) — a retried checkout
    # with the same key returns the existing group instead of creating a new
    # one. Nullable: only set when the client sends the header.
    idempotency_key: Mapped[str | None] = mapped_column(String(255))

    buyer: Mapped["BuyerProfile"] = relationship(back_populates="order_groups")
    orders: Mapped[list["Order"]] = relationship(back_populates="order_group")

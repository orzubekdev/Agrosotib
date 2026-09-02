import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import CancellationReason, DeliveryMethod, OrderStatus, ProductUnit


class Order(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="subtotal_non_negative"),
        CheckConstraint("delivery_fee >= 0", name="delivery_fee_non_negative"),
        CheckConstraint("platform_fee >= 0", name="platform_fee_non_negative"),
        CheckConstraint("total_amount >= 0", name="total_amount_non_negative"),
    )

    # Every order belongs to exactly one checkout group (Phase 7 spec §1) —
    # a single-farmer cart still gets a group of one. NOT NULL is safe on this
    # column specifically because `orders` had no INSERT path (no checkout
    # endpoint existed) before this migration, so the table is always empty
    # when it runs.
    order_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("order_groups.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("buyer_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # farmer_id is the legacy, still-live ownership column (read by many
    # existing call sites) — see docs/PHASE_23_FARMER_TO_SELLER.md. seller_id
    # is the new column, kept in sync at write time (checkout_service /
    # rfq_service order creation); both always hold the same value per row.
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pickup_address_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("addresses.id", ondelete="RESTRICT"), nullable=False
    )
    delivery_address_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("addresses.id", ondelete="SET NULL")
    )
    order_number: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    delivery_method: Mapped[DeliveryMethod] = mapped_column(
        Enum(DeliveryMethod, name="delivery_method"), nullable=False
    )
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, name="order_status"),
        nullable=False,
        default=OrderStatus.PENDING,
        index=True,
    )
    subtotal: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    delivery_fee: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    platform_fee: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="UZS")
    buyer_note: Mapped[str | None] = mapped_column(Text)
    farmer_note: Mapped[str | None] = mapped_column(Text)
    cancellation_reason: Mapped[CancellationReason | None] = mapped_column(
        Enum(CancellationReason, name="cancellation_reason")
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Pickup confirmation code (Phase 12 spec §69-70) — only ever set for
    # DeliveryMethod.PICKUP orders, generated when the farmer marks the order
    # READY_FOR_PICKUP. Hashed exactly like DeliveryRequest.delivery_code_hash
    # (Phase 8); the plaintext is returned once, in the mark-ready response,
    # and never stored.
    pickup_code_hash: Mapped[str | None] = mapped_column(String(64))
    pickup_code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pickup_code_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    order_group: Mapped["OrderGroup"] = relationship(back_populates="orders")
    buyer: Mapped["BuyerProfile"] = relationship(back_populates="orders")
    # foreign_keys pinned to farmer_id: seller_id is a second FK to the same
    # table (kept in sync, not yet relationship-mapped) — see farmer_id's
    # comment above, which would otherwise make this join ambiguous.
    farmer: Mapped["SellerProfile"] = relationship(foreign_keys=[farmer_id])
    pickup_address: Mapped["Address"] = relationship(foreign_keys=[pickup_address_id])
    delivery_address: Mapped["Address | None"] = relationship(foreign_keys=[delivery_address_id])

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", passive_deletes=True
    )
    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", passive_deletes=True
    )
    delivery_request: Mapped["DeliveryRequest | None"] = relationship(
        back_populates="order", uselist=False
    )
    payments: Mapped[list["Payment"]] = relationship(back_populates="order")
    ratings: Mapped[list["Rating"]] = relationship(back_populates="order")


class OrderItem(UUIDMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("unit_price > 0", name="unit_price_positive"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("total_price >= 0", name="total_price_non_negative"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    # Nullable + SET NULL so a later product deletion never erases order history —
    # the snapshot fields below remain the source of truth for what was bought.
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL")
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[ProductUnit] = mapped_column(
        Enum(ProductUnit, name="product_unit"), nullable=False
    )
    total_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    order: Mapped["Order"] = relationship(back_populates="items")
    product: Mapped["Product | None"] = relationship()


class OrderStatusHistory(UUIDMixin, Base):
    __tablename__ = "order_status_history"

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    old_status: Mapped[OrderStatus | None] = mapped_column(Enum(OrderStatus, name="order_status"))
    new_status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, name="order_status"), nullable=False
    )
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    order: Mapped["Order"] = relationship(back_populates="status_history")
    changed_by: Mapped["User | None"] = relationship()

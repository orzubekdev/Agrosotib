"""Stock change audit ledger (spec §109-110) — `Product.available_quantity`
stays the single authoritative mutable column; this is an append-only "why
did it change" log alongside it, not a second source of truth computed by
summing rows. `reference_id` is a free UUID (order_item_id for SALE/
RESERVATION/RELEASE, product_id itself for a farmer ADJUSTMENT/RESTOCK with
no other natural reference) — no FK, since what it points to depends on
`type`."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import InventoryTransactionType


class InventoryTransaction(UUIDMixin, Base):
    __tablename__ = "inventory_transactions"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[InventoryTransactionType] = mapped_column(
        Enum(InventoryTransactionType, name="inventory_transaction_type"),
        nullable=False,
        index=True,
    )
    # Signed — positive for RESTOCK/RELEASE (stock goes up), negative for
    # SALE/RESERVATION (stock goes down); ADJUSTMENT can be either.
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

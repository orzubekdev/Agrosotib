"""Recurring/standing-order architecture (spec §89-91) — table shape only
this phase, no scheduler wired to actually place orders yet (explicitly
"MVP: architecture tayyor," not a working auto-order feature). `next_run_at`
is the hook a future Celery job would read; nothing writes to it today."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import RecurringOrderFrequency, RecurringOrderStatus


class RecurringOrder(UUIDMixin, Base):
    __tablename__ = "recurring_orders"

    buyer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    delivery_address_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("addresses.id", ondelete="SET NULL")
    )
    frequency: Mapped[RecurringOrderFrequency] = mapped_column(
        Enum(RecurringOrderFrequency, name="recurring_order_frequency"), nullable=False
    )
    # 0-6 (Mon-Sun) for WEEKLY, 1-28 for MONTHLY — meaning depends on
    # `frequency`; validated at the service layer, not the DB.
    schedule_day: Mapped[int | None] = mapped_column()
    status: Mapped[RecurringOrderStatus] = mapped_column(
        Enum(RecurringOrderStatus, name="recurring_order_status"),
        nullable=False,
        default=RecurringOrderStatus.ACTIVE,
        index=True,
    )
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    buyer: Mapped["BuyerProfile"] = relationship()
    product: Mapped["Product"] = relationship()
    delivery_address: Mapped["Address | None"] = relationship()

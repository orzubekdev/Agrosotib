"""Buyer-initiated product report (spec §32) — distinct from `Complaint`
(order-scoped, `order_id` NOT NULL); a product can be reported before any
order against it exists. Same minimal shape as `MessageReport`: a flat,
admin-reviewed log, no per-report status/resolution workflow."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import ProductReportReason


class ProductReport(UUIDMixin, Base):
    __tablename__ = "product_reports"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[ProductReportReason] = mapped_column(
        Enum(ProductReportReason, name="product_report_reason"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    product: Mapped["Product"] = relationship()
    reporter: Mapped["User"] = relationship()

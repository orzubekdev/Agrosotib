import uuid
from datetime import date as date_
from datetime import datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import RecipientType


class CommissionRule(UUIDMixin, Base):
    """Spec §38-42 — an optional, more-specific override on top of the
    existing flat `platform_commission_rate` setting (`CommissionService`,
    Phase 10), same "optional override on a config fallback" shape as
    Phase 16's `PricingRule`/Phase 17's `ProductPriceTier`: when no rule
    matches, the flat setting is still the fallback, so "no rules
    configured" is honest, exercised MVP behavior — this table ships
    empty, admin populates it via a future `/admin/commission-rules`
    panel. `percentage`/`fixed_amount` can combine (tiered: X% + a flat
    fee) — at least one must be set, enforced at the service layer."""

    __tablename__ = "commission_rules"

    seller_type: Mapped[RecipientType] = mapped_column(
        Enum(RecipientType, name="recipient_type"), nullable=False, index=True
    )
    # NULL = applies to every category for this seller_type.
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_categories.id", ondelete="SET NULL")
    )
    percentage: Mapped[float | None] = mapped_column(Numeric(5, 4))
    fixed_amount: Mapped[float | None] = mapped_column(Numeric(12, 2))
    min_amount: Mapped[float | None] = mapped_column(Numeric(12, 2))
    max_amount: Mapped[float | None] = mapped_column(Numeric(12, 2))
    active_from: Mapped[date_ | None] = mapped_column(Date)
    active_to: Mapped[date_ | None] = mapped_column(Date)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

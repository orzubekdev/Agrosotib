"""Config-driven delivery pricing (spec §36, §51) — layered on top of the
existing Phase 7/8 `DeliveryFeeService` linear formula rather than replacing
it: a `PricingRule` row is an optional, more specific override (by vehicle
type + weight range + active date window); when none matches, the legacy
flat coefficients (`delivery_base_price`/`delivery_price_per_km`/etc.) are
still the fallback. See docs/database.md §19.3."""

from datetime import date as date_
from datetime import datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, UUIDMixin
from app.models.enums import VehicleType


class PricingRule(UUIDMixin, Base):
    __tablename__ = "pricing_rules"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    # NULL = applies to any vehicle type (a weight-only rule).
    vehicle_type: Mapped[VehicleType | None] = mapped_column(
        Enum(VehicleType, name="vehicle_type", create_type=False)
    )
    min_weight: Mapped[float | None] = mapped_column(Numeric(10, 2))
    max_weight: Mapped[float | None] = mapped_column(Numeric(10, 2))
    base_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    per_km_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    weight_fee: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    # A per-rule multiplier (e.g. a scheduled "weekend rate" rule) — distinct
    # from the always-on peak/night surcharge percentages in Settings, which
    # apply regardless of which rule matched. See docs/database.md §19.3.
    time_multiplier: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=1.0)
    active_from: Mapped[date_ | None] = mapped_column(Date)
    active_to: Mapped[date_ | None] = mapped_column(Date)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SurgeRule(UUIDMixin, Base):
    __tablename__ = "surge_rules"

    min_demand_supply_ratio: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    max_demand_supply_ratio: Mapped[float | None] = mapped_column(Numeric(6, 2))
    multiplier: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

"""Platform commission — docs/business-logic.md §6. Rate is config/env-driven
(`PLATFORM_COMMISSION_RATE`), never hardcoded (Phase 7 spec §30).

`ROUND_HALF_UP` is this project's one global rounding rule (Phase 10 spec
§49) — every monetary calculation in the codebase (this file, `delivery_fee_
service.py`, `ledger_service.py`, `refund_service.py`, `payout_service.py`)
quantizes to 2 decimal places with this same rounding, so two independently
computed figures for the same real-world amount never disagree by a cent
due to a rounding-strategy mismatch.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.core.config import get_settings

TWO_PLACES = Decimal("0.01")


def round_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class CommissionService:
    def __init__(self, commission_rate: float | None = None):
        rate = (
            commission_rate
            if commission_rate is not None
            else get_settings().platform_commission_rate
        )
        self.commission_rate = Decimal(str(rate))

    def calculate(self, subtotal: Decimal) -> Decimal:
        return round_money(subtotal * self.commission_rate)

    def farmer_payout(self, subtotal: Decimal) -> Decimal:
        return subtotal - self.calculate(subtotal)

    @classmethod
    def snapshot_or_default(cls, rate: Decimal | float | None) -> "CommissionService":
        """Spec §42 — every farmer-payout calculation *after* payment time
        (order completion, cancellation reversal, refund clawback, escrow
        release) must use the exact rate frozen on `Payment.commission_
        rate_snapshot` at payment time, not whatever the flat config or a
        `CommissionRule` currently says — otherwise a mid-flight rate
        change would make the buyer-side ledger commission entry and the
        farmer-side payout amount disagree for the same order. `rate=None`
        (a payment that predates this field, or was never looked up) falls
        back to today's flat rate, same as the no-arg constructor."""
        return cls(commission_rate=None if rate is None else float(rate))


def driver_payout_split(
    delivery_fee: Decimal, *, driver_payout_percentage: float | None = None
) -> tuple[Decimal, Decimal]:
    """Splits a delivery leg's fee into (driver_share, platform_margin) —
    Phase 10 spec §29's `DRIVER_PAYOUT_PERCENTAGE` (default 85%). Zero for
    `FARMER_DELIVERY`/`PICKUP` orders, which never call this (spec §30-31 —
    delivery_fee is 0 for those methods in the first place)."""
    percentage = (
        driver_payout_percentage
        if driver_payout_percentage is not None
        else get_settings().driver_payout_percentage
    )
    driver_share = round_money(delivery_fee * Decimal(str(percentage)))
    platform_margin = delivery_fee - driver_share
    return driver_share, platform_margin


@dataclass(frozen=True)
class DriverPayoutBreakdown:
    driver_base_share: Decimal
    driver_surge_share: Decimal
    driver_share: Decimal
    platform_margin: Decimal


def driver_payout_split_detailed(
    total_price: Decimal,
    surge_amount: Decimal,
    *,
    driver_payout_percentage: float | None = None,
    driver_surge_share_percentage: float | None = None,
) -> DriverPayoutBreakdown:
    """Component-aware payout split (spec §54-58) — the surge/demand slice
    of a delivery fee splits at its own, typically higher, share (surge
    exists to pull more drivers onto the road when supply is short) while
    everything else (base+distance+weight+vehicle+urgency+time) splits at
    the ordinary DRIVER_PAYOUT_PERCENTAGE used by `driver_payout_split()`.
    Used at delivery completion, where the full `DeliveryRequest` price
    breakdown is available; the driver-facing offer-card estimate still
    uses the flat `driver_payout_split()` (see delivery.py's DriverOffer
    docstring) since the surge slice isn't worth surfacing pre-accept."""
    settings = get_settings()
    base_pct = Decimal(
        str(
            driver_payout_percentage
            if driver_payout_percentage is not None
            else settings.driver_payout_percentage
        )
    )
    surge_pct = Decimal(
        str(
            driver_surge_share_percentage
            if driver_surge_share_percentage is not None
            else settings.driver_surge_share_percentage
        )
    )
    surge_amount = min(surge_amount, total_price)
    base_amount = total_price - surge_amount
    driver_base_share = round_money(base_amount * base_pct)
    driver_surge_share = round_money(surge_amount * surge_pct)
    driver_share = driver_base_share + driver_surge_share
    platform_margin = total_price - driver_share
    return DriverPayoutBreakdown(
        driver_base_share=driver_base_share,
        driver_surge_share=driver_surge_share,
        driver_share=driver_share,
        platform_margin=platform_margin,
    )

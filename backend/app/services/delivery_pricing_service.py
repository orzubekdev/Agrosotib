"""Driver-facing delivery pricing (Phase 8 spec §35-37).

Phase 7's `DeliveryFeeService` already implements exactly this formula
(base + distance*price_per_km + weight*price_per_kg + vehicle_fee +
urgency_fee, all config-driven) for the buyer-facing "what does delivery
cost" calculation at checkout — see `app/services/delivery_fee_service.py`
and `docs/business-logic.md` §5. Rather than maintain two formulas that
could silently drift apart, `DeliveryPricingService` is that same service
under the name this phase's spec asks for. `calculate()` returns the same
`DeliveryFeeBreakdown` — `total_price` is both what the buyer pays for
delivery (Phase 7) and what's offered to the driver as `offered_price`
(Phase 8, no separate driver-side platform cut in this MVP).
"""

from app.services.delivery_fee_service import DeliveryFeeBreakdown, DeliveryFeeService


class DeliveryPricingService(DeliveryFeeService):
    pass


__all__ = ["DeliveryPricingService", "DeliveryFeeBreakdown"]

"""Delivery fee formula — docs/business-logic.md §5 (Phase 7), extended
Phase 16 spec §36-53 with an optional dynamic-pricing layer:

    legacy (always available, no `db`, or DYNAMIC_PRICING flag off):
        base_price + distance_km*price_per_km + weight_kg*price_per_kg
        + vehicle_fee + urgency_fee

    dynamic (db provided AND DYNAMIC_PRICING on):
        (rule-matched base+distance+weight, or the legacy formula's
        components if no PricingRule matches)
        + time_fee (peak/night surcharge, unconditional)
        + demand_fee (surge multiplier - 1, gated by SURGE_PRICING)
        clamped to [min_delivery_price, max_delivery_price]

Both paths return the same `DeliveryFeeBreakdown` shape, so every existing
caller (`checkout_service.py`) keeps working unchanged — dynamic pricing is
additive, not a breaking rewrite. See docs/database.md §19.3.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import PriceFrozenError
from app.models.delivery import DeliveryRequest
from app.models.enums import DeliveryRequestStatus, DriverStatus, VehicleType
from app.repositories.delivery_repository import (
    DeliveryRequestRepository,
    DriverAssignmentRepository,
)
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.pricing_rule_repository import PricingRuleRepository, SurgeRuleRepository
from app.services.commission_service import round_money as _round
from app.services.feature_flags import DYNAMIC_PRICING, SURGE_PRICING, is_flag_enabled


@dataclass(frozen=True)
class DeliveryFeeBreakdown:
    base_price: Decimal
    distance_price: Decimal
    weight_price: Decimal
    vehicle_fee: Decimal
    urgency_fee: Decimal
    time_fee: Decimal
    demand_fee: Decimal
    discount: Decimal
    total_price: Decimal
    surge_multiplier: float = 1.0


def _demand_supply_ratio(db: Session) -> float:
    deliveries = DeliveryRequestRepository(db)
    drivers = DriverProfileRepository(db)
    searching = deliveries.count_by_status(DeliveryRequestStatus.SEARCHING)
    offer_sent = deliveries.count_by_status(DeliveryRequestStatus.OFFER_SENT)
    demand = searching + offer_sent
    supply = drivers.count_by_status(DriverStatus.AVAILABLE)
    if supply <= 0:
        return float(demand) if demand > 0 else 0.0
    return demand / supply


def _time_surcharge_percent(settings, at: datetime) -> float:
    """Spec §41 — peak/night are plain local hour-of-day windows; no
    holiday calendar is built (a config hook only, see
    docs/database.md §19.3)."""
    hour = at.hour
    percent = 0.0
    if settings.peak_hour_start <= hour < settings.peak_hour_end:
        percent += settings.peak_hour_surcharge_percent
    night_start, night_end = settings.night_hour_start, settings.night_hour_end
    is_night = (
        (hour >= night_start or hour < night_end)
        if night_start > night_end
        else (night_start <= hour < night_end)
    )
    if is_night:
        percent += settings.night_surcharge_percent
    return percent


class DeliveryFeeService:
    def __init__(self, db: Session | None = None):
        self.settings = get_settings()
        self.db = db

    def calculate(
        self,
        *,
        distance_km: float,
        cargo_weight_kg: float,
        vehicle_type: VehicleType | None = None,
        urgent: bool = False,
        at: datetime | None = None,
    ) -> DeliveryFeeBreakdown:
        dynamic = self.db is not None and is_flag_enabled(self.db, DYNAMIC_PRICING)
        if not dynamic:
            return self._calculate_legacy(
                distance_km=distance_km,
                cargo_weight_kg=cargo_weight_kg,
                vehicle_type=vehicle_type,
                urgent=urgent,
            )
        return self._calculate_dynamic(
            distance_km=distance_km,
            cargo_weight_kg=cargo_weight_kg,
            vehicle_type=vehicle_type,
            urgent=urgent,
            at=at or datetime.now(UTC),
        )

    def _calculate_legacy(
        self, *, distance_km: float, cargo_weight_kg: float, vehicle_type, urgent: bool
    ) -> DeliveryFeeBreakdown:
        base_price = Decimal(str(self.settings.delivery_base_price))
        distance_price = Decimal(str(distance_km)) * Decimal(
            str(self.settings.delivery_price_per_km)
        )
        weight_price = Decimal(str(cargo_weight_kg)) * Decimal(
            str(self.settings.delivery_price_per_kg)
        )
        vehicle_fee = (
            Decimal(str(self.settings.delivery_vehicle_fee))
            if vehicle_type is not None and vehicle_type != VehicleType.CAR
            else Decimal("0")
        )
        urgency_fee = Decimal(str(self.settings.delivery_urgency_fee)) if urgent else Decimal("0")
        total = base_price + distance_price + weight_price + vehicle_fee + urgency_fee
        return DeliveryFeeBreakdown(
            base_price=_round(base_price),
            distance_price=_round(distance_price),
            weight_price=_round(weight_price),
            vehicle_fee=_round(vehicle_fee),
            urgency_fee=_round(urgency_fee),
            time_fee=Decimal("0"),
            demand_fee=Decimal("0"),
            discount=Decimal("0"),
            total_price=_round(total),
        )

    def _calculate_dynamic(
        self,
        *,
        distance_km: float,
        cargo_weight_kg: float,
        vehicle_type: VehicleType | None,
        urgent: bool,
        at: datetime,
    ) -> DeliveryFeeBreakdown:
        rule = PricingRuleRepository(self.db).find_match(
            vehicle_type=vehicle_type, weight_kg=cargo_weight_kg, on_date=at.date()
        )
        if rule is not None:
            base_price = Decimal(str(rule.base_price))
            distance_price = Decimal(str(distance_km)) * Decimal(str(rule.per_km_price))
            weight_price = Decimal(str(rule.weight_fee))
            time_multiplier = Decimal(str(rule.time_multiplier))
        else:
            base_price = Decimal(str(self.settings.delivery_base_price))
            distance_price = Decimal(str(distance_km)) * Decimal(
                str(self.settings.delivery_price_per_km)
            )
            weight_price = Decimal(str(cargo_weight_kg)) * Decimal(
                str(self.settings.delivery_price_per_kg)
            )
            time_multiplier = Decimal("1.0")

        vehicle_fee = (
            Decimal(str(self.settings.delivery_vehicle_fee))
            if vehicle_type is not None and vehicle_type != VehicleType.CAR
            else Decimal("0")
        )
        urgency_fee = Decimal(str(self.settings.delivery_urgency_fee)) if urgent else Decimal("0")

        subtotal = (
            base_price + distance_price + weight_price + vehicle_fee + urgency_fee
        ) * time_multiplier

        time_pct = Decimal(str(_time_surcharge_percent(self.settings, at)))
        time_fee = subtotal * time_pct / Decimal("100")

        surge_multiplier = 1.0
        demand_fee = Decimal("0")
        if is_flag_enabled(self.db, SURGE_PRICING):
            ratio = _demand_supply_ratio(self.db)
            surge_rule = SurgeRuleRepository(self.db).find_match(ratio)
            if surge_rule is not None:
                surge_multiplier = min(
                    float(surge_rule.multiplier), self.settings.max_surge_multiplier
                )
                if surge_multiplier > 1.0:
                    demand_fee = (subtotal + time_fee) * Decimal(str(surge_multiplier - 1.0))

        total = subtotal + time_fee + demand_fee
        total = max(Decimal(str(self.settings.min_delivery_price)), total)
        total = min(Decimal(str(self.settings.max_delivery_price)), total)

        return DeliveryFeeBreakdown(
            base_price=_round(base_price),
            distance_price=_round(distance_price),
            weight_price=_round(weight_price),
            vehicle_fee=_round(vehicle_fee),
            urgency_fee=_round(urgency_fee),
            time_fee=_round(time_fee),
            demand_fee=_round(demand_fee),
            discount=Decimal("0"),
            total_price=_round(total),
            surge_multiplier=surge_multiplier,
        )

    def assert_not_frozen(self, delivery_request: DeliveryRequest) -> None:
        """Spec §53, §116 — price may only be recalculated while no driver
        has ever accepted. Callers: the no-driver price-bump escalation
        (`driver_matching_service.py`) and the admin price simulator's
        "apply to this request" action, if it ever gets one."""
        if self.db is None:
            return
        assigned = DriverAssignmentRepository(self.db).has_ever_been_assigned(delivery_request.id)
        if assigned:
            raise PriceFrozenError(
                "This delivery's price is frozen — a driver has already accepted"
            )

    def recalculate_for_request(self, delivery_request: DeliveryRequest) -> DeliveryFeeBreakdown:
        """Recomputes and writes the full breakdown back onto
        `delivery_request`, bumping `pricing_version` — raises
        `PriceFrozenError` if a driver has ever accepted (see
        `assert_not_frozen`). Does not commit; the caller's existing
        transaction does."""
        self.assert_not_frozen(delivery_request)
        breakdown = self.calculate(
            distance_km=float(delivery_request.distance_km or 0),
            cargo_weight_kg=float(delivery_request.cargo_weight_kg),
            vehicle_type=delivery_request.vehicle_type_required,
        )
        delivery_request.base_price = breakdown.base_price
        delivery_request.distance_price = breakdown.distance_price
        delivery_request.weight_price = breakdown.weight_price
        delivery_request.vehicle_fee = breakdown.vehicle_fee
        delivery_request.time_fee = breakdown.time_fee
        delivery_request.demand_fee = breakdown.demand_fee
        delivery_request.discount = breakdown.discount
        delivery_request.total_price = breakdown.total_price
        delivery_request.pricing_version += 1
        return breakdown

    def apply_no_driver_bump(self, delivery_request: DeliveryRequest) -> Decimal:
        """No-driver escalation's price-adjustment step (spec §34, §114):
        once every search radius has been exhausted with no candidate,
        bump the total by NO_DRIVER_PRICE_BUMP_PERCENT before the next
        retry round. Adds onto `demand_fee` (the scarcity-signal component)
        rather than recomputing the whole breakdown, and compounds across
        repeated escalations, capped at MAX_DELIVERY_PRICE like every
        other price path. Does not commit; caller's transaction does."""
        self.assert_not_frozen(delivery_request)
        current_total = Decimal(str(delivery_request.total_price or 0))
        bump_pct = Decimal(str(self.settings.no_driver_price_bump_percent))
        bump_amount = _round(current_total * bump_pct / Decimal("100"))
        ceiling = Decimal(str(self.settings.max_delivery_price))
        new_total = min(current_total + bump_amount, ceiling)
        applied_bump = new_total - current_total
        if applied_bump > 0:
            delivery_request.demand_fee = _round(
                Decimal(str(delivery_request.demand_fee or 0)) + applied_bump
            )
            delivery_request.total_price = _round(new_total)
            delivery_request.pricing_version += 1
        return Decimal(str(delivery_request.total_price))

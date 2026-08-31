from datetime import date

from sqlalchemy import or_, select

from app.models.enums import VehicleType
from app.models.pricing_rule import PricingRule, SurgeRule
from app.repositories.base import BaseRepository


class PricingRuleRepository(BaseRepository[PricingRule]):
    model = PricingRule

    def list_all(self) -> list[PricingRule]:
        return list(self.db.scalars(select(PricingRule).order_by(PricingRule.name)))

    def find_match(
        self, *, vehicle_type: VehicleType | None, weight_kg: float, on_date: date
    ) -> PricingRule | None:
        """Most-specific enabled, currently-active rule for this
        vehicle_type + weight — a rule naming this exact `vehicle_type`
        wins over a vehicle_type-agnostic (NULL) one; among ties, the
        narrowest weight window (by span) wins. `None` means "no rule
        configured for this combination," the caller's cue to fall back to
        the legacy flat formula (spec §36, `docs/database.md` §19.3)."""
        stmt = select(PricingRule).where(
            PricingRule.enabled == True,  # noqa: E712
            or_(PricingRule.vehicle_type == vehicle_type, PricingRule.vehicle_type.is_(None)),
            or_(PricingRule.min_weight.is_(None), PricingRule.min_weight <= weight_kg),
            or_(PricingRule.max_weight.is_(None), PricingRule.max_weight >= weight_kg),
            or_(PricingRule.active_from.is_(None), PricingRule.active_from <= on_date),
            or_(PricingRule.active_to.is_(None), PricingRule.active_to >= on_date),
        )
        candidates = list(self.db.scalars(stmt))
        if not candidates:
            return None

        def _specificity(rule: PricingRule) -> tuple[int, float]:
            vehicle_specific = 0 if rule.vehicle_type == vehicle_type else 1
            span = (
                float(rule.max_weight) - float(rule.min_weight)
                if rule.min_weight is not None and rule.max_weight is not None
                else float("inf")
            )
            return (vehicle_specific, span)

        return min(candidates, key=_specificity)


class SurgeRuleRepository(BaseRepository[SurgeRule]):
    model = SurgeRule

    def list_all(self) -> list[SurgeRule]:
        return list(self.db.scalars(select(SurgeRule).order_by(SurgeRule.min_demand_supply_ratio)))

    def find_match(self, ratio: float) -> SurgeRule | None:
        stmt = select(SurgeRule).where(
            SurgeRule.enabled == True,  # noqa: E712
            SurgeRule.min_demand_supply_ratio <= ratio,
            or_(
                SurgeRule.max_demand_supply_ratio.is_(None),
                SurgeRule.max_demand_supply_ratio >= ratio,
            ),
        )
        candidates = list(self.db.scalars(stmt))
        if not candidates:
            return None
        # Highest min_demand_supply_ratio among matches = the most
        # specific/highest-tier bucket that still contains this ratio.
        return max(candidates, key=lambda r: float(r.min_demand_supply_ratio))

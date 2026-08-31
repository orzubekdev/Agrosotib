"""Admin pricing management (spec §99-102) — CRUD over PricingRule/SurgeRule
plus a price simulator that runs the exact same `DeliveryFeeService` formula
a real checkout would use, so "what would this cost" can never drift from
what actually gets charged (the same "frontend breakdown must match"
guarantee generalized to the admin tool itself)."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import PricingRuleNotFoundError, SurgeRuleNotFoundError
from app.models.admin_action import AdminAction
from app.models.enums import VehicleType
from app.models.pricing_rule import PricingRule, SurgeRule
from app.models.user import User
from app.repositories.pricing_rule_repository import PricingRuleRepository, SurgeRuleRepository
from app.services.delivery_fee_service import DeliveryFeeBreakdown, DeliveryFeeService


class AdminPricingService:
    def __init__(self, db: Session):
        self.db = db
        self.pricing_rules = PricingRuleRepository(db)
        self.surge_rules = SurgeRuleRepository(db)

    def _audit(self, admin: User, action: str, entity_type: str, entity_id: uuid.UUID) -> None:
        self.db.add(
            AdminAction(
                admin_user_id=admin.id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        )

    # -- pricing rules --------------------------------------------------------

    def list_pricing_rules(self) -> list[PricingRule]:
        return self.pricing_rules.list_all()

    def create_pricing_rule(self, admin: User, **fields) -> PricingRule:
        rule = self.pricing_rules.create(PricingRule(**fields))
        self._audit(admin, "PRICING_RULE_CREATED", "pricing_rule", rule.id)
        self.db.commit()
        return rule

    def update_pricing_rule(self, admin: User, rule_id: uuid.UUID, **fields) -> PricingRule:
        rule = self.pricing_rules.get(rule_id)
        if rule is None:
            raise PricingRuleNotFoundError("Pricing rule not found")
        self.pricing_rules.update(rule, **{k: v for k, v in fields.items() if v is not None})
        self._audit(admin, "PRICING_RULE_UPDATED", "pricing_rule", rule.id)
        self.db.commit()
        return rule

    def delete_pricing_rule(self, admin: User, rule_id: uuid.UUID) -> None:
        rule = self.pricing_rules.get(rule_id)
        if rule is None:
            raise PricingRuleNotFoundError("Pricing rule not found")
        self._audit(admin, "PRICING_RULE_DELETED", "pricing_rule", rule.id)
        self.pricing_rules.delete(rule)
        self.db.commit()

    # -- surge rules ------------------------------------------------------------

    def list_surge_rules(self) -> list[SurgeRule]:
        return self.surge_rules.list_all()

    def create_surge_rule(self, admin: User, **fields) -> SurgeRule:
        rule = self.surge_rules.create(SurgeRule(**fields))
        self._audit(admin, "SURGE_RULE_CREATED", "surge_rule", rule.id)
        self.db.commit()
        return rule

    def update_surge_rule(self, admin: User, rule_id: uuid.UUID, **fields) -> SurgeRule:
        rule = self.surge_rules.get(rule_id)
        if rule is None:
            raise SurgeRuleNotFoundError("Surge rule not found")
        self.surge_rules.update(rule, **{k: v for k, v in fields.items() if v is not None})
        self._audit(admin, "SURGE_RULE_UPDATED", "surge_rule", rule.id)
        self.db.commit()
        return rule

    def delete_surge_rule(self, admin: User, rule_id: uuid.UUID) -> None:
        rule = self.surge_rules.get(rule_id)
        if rule is None:
            raise SurgeRuleNotFoundError("Surge rule not found")
        self._audit(admin, "SURGE_RULE_DELETED", "surge_rule", rule.id)
        self.surge_rules.delete(rule)
        self.db.commit()

    # -- simulator ------------------------------------------------------------

    def simulate_price(
        self,
        *,
        distance_km: float,
        cargo_weight_kg: float,
        vehicle_type: VehicleType | None,
        urgent: bool = False,
        on_date: date | None = None,
    ) -> DeliveryFeeBreakdown:
        at = datetime.combine(on_date, datetime.min.time(), tzinfo=UTC) if on_date else None
        return DeliveryFeeService(self.db).calculate(
            distance_km=distance_km,
            cargo_weight_kg=cargo_weight_kg,
            vehicle_type=vehicle_type,
            urgent=urgent,
            at=at,
        )

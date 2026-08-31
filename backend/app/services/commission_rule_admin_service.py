"""Admin CRUD over `CommissionRule` (Phase 18's table, Phase 19's missing
admin surface — flagged by the Phase 18 survey: the repository/model/
`commission_rules.manage` permission all existed, nothing exposed them).
`CommissionRuleRepository.find_match()` (Phase 18) is the read side every
payment already uses; this is purely the admin write side on top of it.
"""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import CommissionRuleNotFoundError
from app.models.commission_rule import CommissionRule
from app.repositories.commission_rule_repository import CommissionRuleRepository
from app.schemas.commission_rule import CommissionRuleCreate, CommissionRuleUpdate


class CommissionRuleAdminService:
    def __init__(self, db: Session):
        self.db = db
        self.rules = CommissionRuleRepository(db)

    def list_all(self) -> list[CommissionRule]:
        return self.rules.list_all()

    def create(self, payload: CommissionRuleCreate) -> CommissionRule:
        rule = CommissionRule(**payload.model_dump())
        self.rules.create(rule)
        self.db.commit()
        return rule

    def _get(self, rule_id: uuid.UUID) -> CommissionRule:
        rule = self.rules.get(rule_id)
        if rule is None:
            raise CommissionRuleNotFoundError("Commission rule not found")
        return rule

    def update(self, rule_id: uuid.UUID, payload: CommissionRuleUpdate) -> CommissionRule:
        rule = self._get(rule_id)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(rule, field, value)
        self.db.commit()
        return rule

    def delete(self, rule_id: uuid.UUID) -> None:
        rule = self._get(rule_id)
        self.db.delete(rule)
        self.db.commit()

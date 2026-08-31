import uuid
from datetime import date

from sqlalchemy import or_, select

from app.models.commission_rule import CommissionRule
from app.models.enums import RecipientType
from app.repositories.base import BaseRepository


class CommissionRuleRepository(BaseRepository[CommissionRule]):
    model = CommissionRule

    def list_all(self) -> list[CommissionRule]:
        return list(self.db.scalars(select(CommissionRule).order_by(CommissionRule.seller_type)))

    def find_match(
        self,
        *,
        seller_type: RecipientType,
        category_id: uuid.UUID | None,
        on_date: date,
    ) -> CommissionRule | None:
        """Most-specific enabled, currently-active rule for this seller
        type + category — a category-specific rule wins over a
        category-agnostic (NULL) one. `None` means "no rule configured,"
        the caller's cue to fall back to the flat `platform_commission_
        rate` setting (spec §38, same pattern as Phase 16's `PricingRule.
        find_match`)."""
        stmt = select(CommissionRule).where(
            CommissionRule.enabled == True,  # noqa: E712
            CommissionRule.seller_type == seller_type,
            or_(CommissionRule.category_id == category_id, CommissionRule.category_id.is_(None)),
            or_(CommissionRule.active_from.is_(None), CommissionRule.active_from <= on_date),
            or_(CommissionRule.active_to.is_(None), CommissionRule.active_to >= on_date),
        )
        candidates = list(self.db.scalars(stmt))
        if not candidates:
            return None
        # Category-specific (non-NULL) beats category-agnostic.
        return min(candidates, key=lambda r: 0 if r.category_id == category_id else 1)

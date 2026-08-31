import uuid
from datetime import date

from sqlalchemy import func, or_, select

from app.models.buyer import BuyerProfile
from app.models.enums import BusinessType, BuyerStatus
from app.models.user import User
from app.repositories.base import BaseRepository


class BuyerProfileRepository(BaseRepository[BuyerProfile]):
    model = BuyerProfile

    def get_by_user_id(self, user_id: uuid.UUID) -> BuyerProfile | None:
        return self.db.scalars(select(BuyerProfile).where(BuyerProfile.user_id == user_id)).first()

    def list_paginated(
        self,
        *,
        business_type: BusinessType | None = None,
        status: BuyerStatus | None = None,
        min_rating: float | None = None,
        created_after: date | None = None,
        created_before: date | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[BuyerProfile], int]:
        """Admin buyer list — filter/search/paginate (Phase 5 spec §20)."""
        base = select(BuyerProfile).join(User, BuyerProfile.user_id == User.id)

        if business_type is not None:
            base = base.where(BuyerProfile.business_type == business_type)
        if status is not None:
            base = base.where(BuyerProfile.status == status)
        if min_rating is not None:
            base = base.where(BuyerProfile.rating >= min_rating)
        if created_after is not None:
            base = base.where(BuyerProfile.created_at >= created_after)
        if created_before is not None:
            base = base.where(BuyerProfile.created_at <= created_before)
        if search:
            pattern = f"%{search}%"
            base = base.where(
                or_(BuyerProfile.company_name.ilike(pattern), User.phone.ilike(pattern))
            )

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(BuyerProfile.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

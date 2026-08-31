import uuid
from datetime import date

from sqlalchemy import func, or_, select

from app.models.enums import FarmerStatus, VerificationStatus
from app.models.farmer import FarmerProfile
from app.models.user import User
from app.repositories.base import BaseRepository


class FarmerProfileRepository(BaseRepository[FarmerProfile]):
    model = FarmerProfile

    def get_by_user_id(self, user_id: uuid.UUID) -> FarmerProfile | None:
        return self.db.scalars(
            select(FarmerProfile).where(FarmerProfile.user_id == user_id)
        ).first()

    def list_paginated(
        self,
        *,
        verification_status: VerificationStatus | None = None,
        status: FarmerStatus | None = None,
        min_rating: float | None = None,
        created_after: date | None = None,
        created_before: date | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[FarmerProfile], int]:
        """Admin farmer list — filter/search/paginate (Phase 4 spec §19)."""
        base = select(FarmerProfile).join(User, FarmerProfile.user_id == User.id)

        if verification_status is not None:
            base = base.where(FarmerProfile.verification_status == verification_status)
        if status is not None:
            base = base.where(FarmerProfile.status == status)
        if min_rating is not None:
            base = base.where(FarmerProfile.rating >= min_rating)
        if created_after is not None:
            base = base.where(FarmerProfile.created_at >= created_after)
        if created_before is not None:
            base = base.where(FarmerProfile.created_at <= created_before)
        if search:
            pattern = f"%{search}%"
            base = base.where(
                or_(FarmerProfile.business_name.ilike(pattern), User.phone.ilike(pattern))
            )

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(FarmerProfile.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

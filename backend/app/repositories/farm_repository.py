import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models.farmer import Farm
from app.repositories.base import BaseRepository


class FarmRepository(BaseRepository[Farm]):
    model = Farm

    def list_by_farmer(self, farmer_id: uuid.UUID, *, active_only: bool = True) -> list[Farm]:
        stmt = select(Farm).where(Farm.farmer_id == farmer_id)
        if active_only:
            stmt = stmt.where(Farm.is_active.is_(True))
        return list(self.db.scalars(stmt.order_by(Farm.created_at.desc())))

    def get_active(self, farm_id: uuid.UUID) -> Farm | None:
        return self.db.scalars(
            select(Farm).where(Farm.id == farm_id, Farm.is_active.is_(True))
        ).first()

    def get_first_with_address(self, farmer_id: uuid.UUID):
        """One query (JOIN, not lazy-load-per-farm) — used by the public
        profile to surface a representative city/district."""
        stmt = (
            select(Farm)
            .where(Farm.farmer_id == farmer_id, Farm.is_active.is_(True))
            .options(joinedload(Farm.address))
            .order_by(Farm.created_at)
            .limit(1)
        )
        return self.db.scalars(stmt).first()

    def count_by_farmer(self, farmer_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Farm)
            .where(Farm.farmer_id == farmer_id, Farm.is_active.is_(True))
        )
        return self.db.scalar(stmt) or 0

    def counts_by_farmer_ids(self, farmer_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        """Batched — one query for a whole page of farmers instead of one
        COUNT per row (Phase 4 spec §33: no N+1)."""
        if not farmer_ids:
            return {}
        stmt = (
            select(Farm.farmer_id, func.count())
            .where(Farm.farmer_id.in_(farmer_ids), Farm.is_active.is_(True))
            .group_by(Farm.farmer_id)
        )
        return dict(self.db.execute(stmt).all())

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import aliased

from app.models.address import Address
from app.repositories.base import BaseRepository


class AddressRepository(BaseRepository[Address]):
    model = Address

    def distance_km(self, address_a_id: uuid.UUID, address_b_id: uuid.UUID) -> float | None:
        """Great-circle distance between two saved addresses via PostGIS
        ST_Distance on `geography` columns (meters, converted to km) — Phase
        7 spec §35. None if either address doesn't exist."""
        a = aliased(Address)
        b = aliased(Address)
        stmt = (
            select(func.ST_Distance(a.location, b.location) / 1000.0)
            .select_from(a, b)
            .where(a.id == address_a_id, b.id == address_b_id)
        )
        return self.db.scalar(stmt)

    def list_by_user(self, user_id: uuid.UUID) -> list[Address]:
        return list(
            self.db.scalars(
                select(Address).where(Address.user_id == user_id).order_by(Address.created_at)
            )
        )

    def count_by_user(self, user_id: uuid.UUID) -> int:
        return (
            self.db.scalar(
                select(func.count()).select_from(Address).where(Address.user_id == user_id)
            )
            or 0
        )

    def unset_default_for_user(
        self, user_id: uuid.UUID, *, exclude_id: uuid.UUID | None = None
    ) -> None:
        """Clears is_default on every other address for this user — the
        caller is expected to be inside the same DB transaction as the
        insert/update that sets the new default (Phase 5 spec §10)."""
        stmt = update(Address).where(Address.user_id == user_id, Address.is_default.is_(True))
        if exclude_id is not None:
            stmt = stmt.where(Address.id != exclude_id)
        self.db.execute(stmt.values(is_default=False))

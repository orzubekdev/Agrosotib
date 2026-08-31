from sqlalchemy import select

from app.models.region import Region
from app.repositories.base import BaseRepository


class RegionRepository(BaseRepository[Region]):
    model = Region

    def list_active(self) -> list[Region]:
        return list(self.db.scalars(select(Region).where(Region.is_active == True)))  # noqa: E712

    def get_by_code(self, code: str) -> Region | None:
        return self.db.scalar(select(Region).where(Region.code == code))

    def get_unknown(self) -> Region:
        """The seeded "Noma'lum" (UNK) sentinel row every unresolved address
        falls back to for aggregation purposes (`docs/database.md` §18) —
        always exists, seeded by migration `b0d2f4a6c8e1`."""
        region = self.get_by_code("UNK")
        if region is None:  # pragma: no cover - seed data invariant
            raise RuntimeError("UNK sentinel region missing — seed data corrupted")
        return region

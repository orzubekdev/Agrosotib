import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models.delivery import DriverOffer
from app.models.driver_cooldown import DriverCooldown
from app.repositories.base import BaseRepository


class DriverCooldownRepository(BaseRepository[DriverCooldown]):
    model = DriverCooldown

    def list_active_driver_ids(self, *, now: datetime) -> list[uuid.UUID]:
        """Drivers currently in a reject-cooldown window — excluded from
        candidate search (Phase 13 spec §27-28)."""
        stmt = select(DriverCooldown.driver_id).where(DriverCooldown.expires_at > now).distinct()
        return list(self.db.scalars(stmt))

    def count_recent_offers(self, driver_id: uuid.UUID, *, since: datetime) -> int:
        """Not cooldown-specific, but lives here since it feeds the same
        fairness concern (spec §27, driver_ranking_weight_fairness)."""
        return (
            self.db.scalar(
                select(func.count())
                .select_from(DriverOffer)
                .where(DriverOffer.driver_id == driver_id, DriverOffer.sent_at >= since)
            )
            or 0
        )

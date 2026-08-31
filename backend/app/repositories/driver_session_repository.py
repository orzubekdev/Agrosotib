import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models.driver_session import DriverSession
from app.repositories.base import BaseRepository


class DriverSessionRepository(BaseRepository[DriverSession]):
    model = DriverSession

    def get_open(self, driver_id: uuid.UUID) -> DriverSession | None:
        stmt = select(DriverSession).where(
            DriverSession.driver_id == driver_id, DriverSession.ended_at.is_(None)
        )
        return self.db.scalar(stmt)

    def total_online_seconds(
        self, driver_id: uuid.UUID, date_from: datetime, date_to: datetime
    ) -> float:
        stmt = select(func.coalesce(func.sum(DriverSession.duration_seconds), 0)).where(
            DriverSession.driver_id == driver_id,
            DriverSession.ended_at.is_not(None),
            DriverSession.started_at >= date_from,
            DriverSession.started_at <= date_to,
        )
        return float(self.db.scalar(stmt) or 0)

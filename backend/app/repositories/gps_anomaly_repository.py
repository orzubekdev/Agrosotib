import uuid

from sqlalchemy import func, select

from app.models.gps_anomaly import GpsAnomaly
from app.repositories.base import BaseRepository


class GpsAnomalyRepository(BaseRepository[GpsAnomaly]):
    model = GpsAnomaly

    def list_for_driver(self, driver_id: uuid.UUID, *, limit: int = 50) -> list[GpsAnomaly]:
        stmt = (
            select(GpsAnomaly)
            .where(GpsAnomaly.driver_id == driver_id)
            .order_by(GpsAnomaly.detected_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def list_paginated(self, *, page: int = 1, page_size: int = 20) -> tuple[list[GpsAnomaly], int]:
        total = self.db.scalar(select(func.count()).select_from(GpsAnomaly)) or 0
        stmt = (
            select(GpsAnomaly)
            .order_by(GpsAnomaly.detected_at.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return list(self.db.scalars(stmt)), total

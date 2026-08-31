from sqlalchemy import select

from app.models.metrics_dictionary import MetricDefinition
from app.repositories.base import BaseRepository


class MetricsDictionaryRepository(BaseRepository[MetricDefinition]):
    model = MetricDefinition

    def list_all(self) -> list[MetricDefinition]:
        stmt = select(MetricDefinition).order_by(MetricDefinition.metric_name)
        return list(self.db.scalars(stmt))

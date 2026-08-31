"""Read-only access to `metrics_dictionary` (spec §92-93) — seeded once by
migration `b0d2f4a6c8e1`, never written to by application code."""

from sqlalchemy.orm import Session

from app.models.metrics_dictionary import MetricDefinition
from app.repositories.metrics_dictionary_repository import MetricsDictionaryRepository


class MetricsDictionaryService:
    def __init__(self, db: Session):
        self.repo = MetricsDictionaryRepository(db)

    def list_all(self) -> list[MetricDefinition]:
        return self.repo.list_all()

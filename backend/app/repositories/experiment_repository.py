import uuid

from sqlalchemy import select

from app.models.experiment import Experiment, ExperimentAssignment, ExperimentVariant
from app.repositories.base import BaseRepository


class ExperimentRepository(BaseRepository[Experiment]):
    model = Experiment

    def get_by_key(self, key: str) -> Experiment | None:
        return self.db.scalars(select(Experiment).where(Experiment.key == key)).first()

    def list_all(self) -> list[Experiment]:
        return list(self.db.scalars(select(Experiment).order_by(Experiment.created_at.desc())))


class ExperimentAssignmentRepository(BaseRepository[ExperimentAssignment]):
    model = ExperimentAssignment

    def get_for_user(
        self, experiment_id: uuid.UUID, user_id: uuid.UUID
    ) -> ExperimentAssignment | None:
        return self.db.scalars(
            select(ExperimentAssignment).where(
                ExperimentAssignment.experiment_id == experiment_id,
                ExperimentAssignment.user_id == user_id,
            )
        ).first()

    def conversion_counts(self, experiment_id: uuid.UUID) -> dict[str, tuple[int, int]]:
        """`{variant_key: (assigned_count, converted_count)}` — the raw
        inputs a caller turns into a conversion rate per variant."""
        rows = self.db.scalars(
            select(ExperimentAssignment).where(ExperimentAssignment.experiment_id == experiment_id)
        )
        counts: dict[str, list[int]] = {}
        for row in rows:
            bucket = counts.setdefault(row.variant_key, [0, 0])
            bucket[0] += 1
            if row.converted_at is not None:
                bucket[1] += 1
        return {key: (assigned, converted) for key, (assigned, converted) in counts.items()}


class ExperimentVariantRepository(BaseRepository[ExperimentVariant]):
    model = ExperimentVariant

    def list_for_experiment(self, experiment_id: uuid.UUID) -> list[ExperimentVariant]:
        return list(
            self.db.scalars(
                select(ExperimentVariant).where(ExperimentVariant.experiment_id == experiment_id)
            )
        )

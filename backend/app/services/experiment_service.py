"""A/B testing architecture (Phase 19 spec §102-103) — CRUD + deterministic
assignment, no engine wired to real traffic (see `app/models/experiment.py`'s
docstring for why: nothing in this codebase currently has two UI variants
to diverge into). `variant_for()` is still real, working logic a future
caller can use the moment it needs to — assignment is stable per user
(hash-bucketed, not random-per-call) and persisted so re-asking always
returns the same variant.
"""

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import ExperimentKeyExistsError, ExperimentNotFoundError
from app.models.experiment import Experiment, ExperimentAssignment, ExperimentVariant
from app.repositories.experiment_repository import (
    ExperimentAssignmentRepository,
    ExperimentRepository,
    ExperimentVariantRepository,
)


class ExperimentService:
    def __init__(self, db: Session):
        self.db = db
        self.experiments = ExperimentRepository(db)
        self.variants = ExperimentVariantRepository(db)
        self.assignments = ExperimentAssignmentRepository(db)

    def list_all(self) -> list[Experiment]:
        return self.experiments.list_all()

    def create(self, key: str, name: str, variants: list[tuple[str, int]]) -> Experiment:
        if self.experiments.get_by_key(key) is not None:
            raise ExperimentKeyExistsError(f"Experiment '{key}' already exists")
        experiment = Experiment(key=key, name=name)
        self.experiments.create(experiment)
        for variant_key, weight in variants:
            self.db.add(
                ExperimentVariant(experiment_id=experiment.id, key=variant_key, weight=weight)
            )
        self.db.commit()
        return experiment

    def _get(self, experiment_id: uuid.UUID) -> Experiment:
        experiment = self.experiments.get(experiment_id)
        if experiment is None:
            raise ExperimentNotFoundError("Experiment not found")
        return experiment

    def conversion_report(self, experiment_id: uuid.UUID) -> dict[str, dict[str, float | int]]:
        counts = self.assignments.conversion_counts(experiment_id)
        return {
            variant_key: {
                "assigned": assigned,
                "converted": converted,
                "conversion_rate": round(converted / assigned * 100, 2) if assigned else 0.0,
            }
            for variant_key, (assigned, converted) in counts.items()
        }

    def variant_for(self, experiment_key: str, user_id: uuid.UUID) -> str | None:
        """Deterministic bucketing: `sha256(experiment_key:user_id)` mod
        total weight picks the variant, so the same user always lands in
        the same bucket without needing to look up a prior assignment
        first — the assignment row is written the first time, read
        thereafter, but the bucket itself never depends on write order."""
        experiment = self.experiments.get_by_key(experiment_key)
        if experiment is None:
            return None

        existing = self.assignments.get_for_user(experiment.id, user_id)
        if existing is not None:
            return existing.variant_key

        variants = self.variants.list_for_experiment(experiment.id)
        if not variants:
            return None
        total_weight = sum(v.weight for v in variants)
        digest = hashlib.sha256(f"{experiment_key}:{user_id}".encode()).hexdigest()
        bucket = int(digest, 16) % total_weight

        cumulative = 0
        chosen = variants[-1].key
        for variant in variants:
            cumulative += variant.weight
            if bucket < cumulative:
                chosen = variant.key
                break

        self.db.add(
            ExperimentAssignment(
                experiment_id=experiment.id,
                user_id=user_id,
                variant_key=chosen,
                assigned_at=datetime.now(UTC),
            )
        )
        self.db.commit()
        return chosen

    def mark_converted(self, experiment_key: str, user_id: uuid.UUID) -> None:
        experiment = self.experiments.get_by_key(experiment_key)
        if experiment is None:
            return
        assignment = self.assignments.get_for_user(experiment.id, user_id)
        if assignment is not None and assignment.converted_at is None:
            assignment.converted_at = datetime.now(UTC)
            self.db.commit()

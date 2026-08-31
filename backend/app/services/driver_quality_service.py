"""Combined driver reputation score (spec §81-83) — read-time computed,
not a stored column, per this project's "don't store what's computable"
precedent (same reasoning as `cancellation_stats()`'s docstring). Distinct
from `_score()` in driver_matching_service.py, which ranks candidates for
one dispatch round; this is a standalone admin-facing quality figure
(0-100) with its own spec §82 weight distribution.

A driver with no history yet scores 1.0 (perfect) on every component that
has no signal — same "don't penalize a brand-new driver" precedent as the
dispatch ranking score's completion_rate handling.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.driver import DriverProfile
from app.repositories.delivery_repository import DriverAssignmentRepository
from app.repositories.driver_repository import DriverProfileRepository


@dataclass(frozen=True)
class DriverQualityScore:
    rating_score: float
    completion_score: float
    acceptance_score: float
    cancellation_score: float
    on_time_score: float
    overall: float


class DriverQualityService:
    def __init__(self, db: Session, settings: Settings | None = None):
        self.db = db
        self.settings = settings or get_settings()
        self.assignments = DriverAssignmentRepository(db)
        self.drivers = DriverProfileRepository(db)

    def score(self, driver: DriverProfile) -> DriverQualityScore:
        rating_score = min(max(float(driver.rating) / 5.0, 0.0), 1.0)

        total = self.assignments.count_all_by_driver(driver.id)
        completion_score = (
            1.0 if total == 0 else self.assignments.count_completed_by_driver(driver.id) / total
        )

        acceptance_score = min(max(float(driver.acceptance_rate) / 100.0, 0.0), 1.0)

        cancelled, cancel_total = self.assignments.cancellation_stats(driver.id)
        cancellation_score = 1.0 if cancel_total == 0 else 1.0 - (cancelled / cancel_total)

        on_time, on_time_total = self.assignments.on_time_stats(driver.id)
        on_time_score = 1.0 if on_time_total == 0 else on_time / on_time_total

        overall = (
            rating_score * self.settings.driver_quality_weight_rating
            + completion_score * self.settings.driver_quality_weight_completion
            + acceptance_score * self.settings.driver_quality_weight_acceptance
            + cancellation_score * self.settings.driver_quality_weight_cancellation
            + on_time_score * self.settings.driver_quality_weight_on_time
        ) * 100

        return DriverQualityScore(
            rating_score=round(rating_score, 4),
            completion_score=round(completion_score, 4),
            acceptance_score=round(acceptance_score, 4),
            cancellation_score=round(cancellation_score, 4),
            on_time_score=round(on_time_score, 4),
            overall=round(overall, 2),
        )

    def score_for_driver_id(self, driver_id: uuid.UUID) -> DriverQualityScore | None:
        driver = self.drivers.get(driver_id)
        if driver is None:
            return None
        return self.score(driver)

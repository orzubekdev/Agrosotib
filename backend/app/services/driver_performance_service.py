"""Per-driver performance (Phase 13 spec §52, §71) — composes the same
`AnalyticsRepository` aggregation queries `AnalyticsService` uses (Phase
11), filtered to one driver, plus the two rate stats that already live as
DB-level driver-scoped queries (`DriverOfferRepository.acceptance_stats`,
`DriverAssignmentRepository.cancellation_stats`)."""

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.core.exceptions import DriverNotFoundError
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.delivery_repository import DriverAssignmentRepository, DriverOfferRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.schemas.driver_performance import DriverPerformanceRead


def _rate(numerator: int, denominator: int) -> float:
    return round(numerator / denominator * 100, 2) if denominator else 0.0


class DriverPerformanceService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AnalyticsRepository(db)
        self.drivers = DriverProfileRepository(db)
        self.offers = DriverOfferRepository(db)
        self.assignments = DriverAssignmentRepository(db)

    def get(self, driver_id: uuid.UUID, date_from: date, date_to: date) -> DriverPerformanceRead:
        driver = self.drivers.get(driver_id)
        if driver is None:
            raise DriverNotFoundError("Driver not found")

        accepted, respondable = self.offers.acceptance_stats(driver_id)
        cancelled, total_assignments = self.assignments.cancellation_stats(driver_id)

        return DriverPerformanceRead(
            date_from=date_from,
            date_to=date_to,
            completed_deliveries=self.repo.driver_completed_deliveries(
                date_from, date_to, driver_id=driver_id
            ),
            acceptance_rate=_rate(accepted, respondable),
            cancellation_rate=_rate(cancelled, total_assignments),
            average_rating=float(driver.rating),
            average_delivery_seconds=self.repo.average_delivery_seconds(
                date_from, date_to, driver_id=driver_id
            ),
            total_distance_km=self.repo.sum_delivery_distance_km(driver_id, date_from, date_to),
            total_earnings=float(self.repo.sum_driver_earnings(driver_id, date_from, date_to)),
        )

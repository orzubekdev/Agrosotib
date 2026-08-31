"""Per-driver performance composition (Phase 13 spec §52, §71) — the
`/admin/drivers/{id}/performance` endpoint's service layer. DB required."""

import uuid
from datetime import date, timedelta

import pytest

from app.core.exceptions import DriverNotFoundError
from app.services.driver_performance_service import DriverPerformanceService
from tests.factories import make_available_driver


def test_get_raises_for_unknown_driver(db):
    with pytest.raises(DriverNotFoundError):
        DriverPerformanceService(db).get(
            uuid.uuid4(), date_from=date.today() - timedelta(days=30), date_to=date.today()
        )


def test_get_returns_zeroed_stats_for_a_driver_with_no_history(db):
    driver = make_available_driver(db)

    result = DriverPerformanceService(db).get(
        driver.id, date_from=date.today() - timedelta(days=30), date_to=date.today()
    )

    assert result.completed_deliveries == 0
    assert result.acceptance_rate == 0.0
    assert result.cancellation_rate == 0.0
    assert result.average_rating == float(driver.rating)
    assert result.total_distance_km == 0
    assert result.total_earnings == 0.0

"""Pure logic — no DB needed. ETA + staleness (Phase 9 spec §21-22, test #25
ETA, test #26 stale location)."""

from datetime import UTC, datetime, timedelta

from app.services.eta_service import EtaService
from app.services.routing_service import RoutePoint, SimpleRoutingProvider


def test_estimate_returns_distance_and_eta():
    service = EtaService(SimpleRoutingProvider(average_speed_kmh=60))
    now = datetime.now(UTC)
    result = service.estimate(
        driver_point=RoutePoint(41.31, 69.24),
        destination_point=RoutePoint(41.35, 69.30),
        location_updated_at=now,
        now=now,
    )
    assert result.distance_km > 0
    assert result.eta_minutes > 0
    assert result.is_stale is False


def test_estimate_flags_stale_location():
    service = EtaService(SimpleRoutingProvider(average_speed_kmh=30))
    now = datetime.now(UTC)
    stale_fix = now - timedelta(seconds=service.settings.location_stale_seconds + 10)
    result = service.estimate(
        driver_point=RoutePoint(41.31, 69.24),
        destination_point=RoutePoint(41.35, 69.30),
        location_updated_at=stale_fix,
        now=now,
    )
    assert result.is_stale is True


def test_estimate_fresh_location_not_stale():
    service = EtaService(SimpleRoutingProvider(average_speed_kmh=30))
    now = datetime.now(UTC)
    fresh_fix = now - timedelta(seconds=5)
    result = service.estimate(
        driver_point=RoutePoint(41.31, 69.24),
        destination_point=RoutePoint(41.35, 69.30),
        location_updated_at=fresh_fix,
        now=now,
    )
    assert result.is_stale is False


def test_estimate_identical_points_zero_distance_and_eta():
    service = EtaService(SimpleRoutingProvider(average_speed_kmh=30))
    now = datetime.now(UTC)
    point = RoutePoint(41.31, 69.24)
    result = service.estimate(
        driver_point=point, destination_point=point, location_updated_at=now, now=now
    )
    assert result.distance_km == 0.0
    assert result.eta_minutes == 0.0

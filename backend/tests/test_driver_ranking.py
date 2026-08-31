"""Pure logic — no DB needed. Driver ranking score (Phase 8 spec §17, test
#12). Model instances are constructed in-memory only, never flushed."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.models.driver import DriverProfile, Vehicle
from app.models.enums import VehicleType
from app.services.driver_matching_service import _score


def _driver(*, rating=5, acceptance_rate=100, idle_minutes=0) -> DriverProfile:
    return DriverProfile(
        rating=Decimal(str(rating)),
        acceptance_rate=Decimal(str(acceptance_rate)),
        current_location_updated_at=datetime.now(UTC) - timedelta(minutes=idle_minutes),
    )


def _vehicle(*, capacity_kg=1000, vehicle_type=VehicleType.VAN) -> Vehicle:
    return Vehicle(capacity_kg=Decimal(str(capacity_kg)), vehicle_type=vehicle_type)


def test_closer_driver_scores_lower_all_else_equal():
    driver = _driver()
    vehicle = _vehicle()
    near = _score(
        distance_km=1,
        radius_km=10,
        driver=driver,
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=datetime.now(UTC),
    )
    far = _score(
        distance_km=9,
        radius_km=10,
        driver=driver,
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=datetime.now(UTC),
    )
    assert near < far


def test_higher_rated_driver_scores_lower():
    vehicle = _vehicle()
    now = datetime.now(UTC)
    good = _score(
        distance_km=5,
        radius_km=10,
        driver=_driver(rating=5),
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=now,
    )
    bad = _score(
        distance_km=5,
        radius_km=10,
        driver=_driver(rating=1),
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=now,
    )
    assert good < bad


def test_higher_acceptance_rate_scores_lower():
    vehicle = _vehicle()
    now = datetime.now(UTC)
    reliable = _score(
        distance_km=5,
        radius_km=10,
        driver=_driver(acceptance_rate=100),
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=now,
    )
    unreliable = _score(
        distance_km=5,
        radius_km=10,
        driver=_driver(acceptance_rate=10),
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=now,
    )
    assert reliable < unreliable


def test_exact_vehicle_type_match_has_no_match_penalty():
    driver = _driver()
    now = datetime.now(UTC)
    matched = _score(
        distance_km=5,
        radius_km=10,
        driver=driver,
        vehicle=_vehicle(capacity_kg=10000),  # wildly oversized
        cargo_weight_kg=500,
        vehicle_type_required=VehicleType.VAN,  # explicit requirement -> match penalty is 0
        now=now,
    )
    unmatched = _score(
        distance_km=5,
        radius_km=10,
        driver=driver,
        vehicle=_vehicle(capacity_kg=10000),
        cargo_weight_kg=500,
        vehicle_type_required=None,  # no requirement -> oversize penalty applies
        now=now,
    )
    assert matched < unmatched


def test_fresher_location_scores_lower():
    vehicle = _vehicle()
    now = datetime.now(UTC)
    fresh = _score(
        distance_km=5,
        radius_km=10,
        driver=_driver(idle_minutes=0),
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=now,
    )
    stale = _score(
        distance_km=5,
        radius_km=10,
        driver=_driver(idle_minutes=120),
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=now,
    )
    assert fresh < stale


def test_no_location_timestamp_gets_worst_idle_score():
    vehicle = _vehicle()
    driver = DriverProfile(
        rating=Decimal("5"), acceptance_rate=Decimal("100"), current_location_updated_at=None
    )
    stale = _score(
        distance_km=5,
        radius_km=10,
        driver=_driver(idle_minutes=120),
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=datetime.now(UTC),
    )
    never = _score(
        distance_km=5,
        radius_km=10,
        driver=driver,
        vehicle=vehicle,
        cargo_weight_kg=500,
        vehicle_type_required=None,
        now=datetime.now(UTC),
    )
    # Both hit the idle-score cap of 1.0 (>=60 min stale, or never reported).
    assert stale == never

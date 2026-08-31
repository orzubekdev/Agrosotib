"""Pure logic — no DB, no Redis needed. Phase 16: vehicle weight tiers,
legacy vs dynamic delivery pricing, no-driver price bump, driver payout
split, GPS anomaly heuristics, routing cache, driver quality weights, and
taxonomy sanity."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.core.config import get_settings
from app.models.enums import (
    DeliveryRequestStatus,
    DriverOfferStatus,
    GpsAnomalyType,
    RejectionReason,
    VehicleType,
)
from app.services.commission_service import driver_payout_split_detailed
from app.services.delivery_fee_service import DeliveryFeeService
from app.services.feature_flags import _DEFAULTS as FEATURE_FLAG_DEFAULTS
from app.services.gps_anomaly_service import GpsAnomalyDetector
from app.services.routing_service import CachedRoutingProvider, RoutePoint, SimpleRoutingProvider
from app.services.vehicle_matching import determine_required_vehicle_type

# -- Taxonomy sanity (additive-not-rename enum strategy) --------------------


def test_offer_sent_and_wrong_vehicle_are_additive_not_renames():
    assert DeliveryRequestStatus.OFFER_SENT.value == "OFFER_SENT"
    assert DeliveryRequestStatus.SEARCHING.value == "SEARCHING"
    assert RejectionReason.WRONG_VEHICLE.value == "WRONG_VEHICLE"
    # SENT is kept as the DriverOfferStatus name (spec naming difference
    # only, see enums.py docstring) — not renamed to OFFER_SENT, which
    # would collide in meaning with DeliveryRequestStatus.OFFER_SENT.
    assert DriverOfferStatus.SENT.value == "SENT"


def test_gps_anomaly_type_members():
    assert {t.value for t in GpsAnomalyType} == {
        "IMPOSSIBLE_SPEED",
        "LOCATION_JUMP",
        "FAKE_STATIONARY",
        "OTHER",
    }


def test_new_feature_flags_have_defaults():
    assert set(FEATURE_FLAG_DEFAULTS) == {
        "SMART_DISPATCH",
        "DYNAMIC_PRICING",
        "PARALLEL_OFFERS",
        "SURGE_PRICING",
    }
    assert FEATURE_FLAG_DEFAULTS["PARALLEL_OFFERS"] is False


# -- Vehicle weight-tier determination (spec §36-40) -------------------------


def test_vehicle_weight_tiers_pick_the_right_bucket():
    settings = get_settings()
    assert determine_required_vehicle_type(50, settings) == VehicleType.CAR
    assert determine_required_vehicle_type(300, settings) == VehicleType.MINIVAN
    assert determine_required_vehicle_type(1000, settings) == VehicleType.VAN
    assert determine_required_vehicle_type(2000, settings) == VehicleType.TRUCK


def test_vehicle_weight_tier_boundary_is_inclusive_on_the_lighter_tier():
    settings = get_settings()
    # thresholds default "100,500,1500" — `weight_kg <= threshold` means
    # exactly 100kg still fits in CAR; anything past it tips to MINIVAN.
    assert determine_required_vehicle_type(100, settings) == VehicleType.CAR
    assert determine_required_vehicle_type(100.01, settings) == VehicleType.MINIVAN


# -- Delivery pricing: legacy path (no db / flag off) unchanged ------------


def test_legacy_formula_unchanged_without_db():
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=10, cargo_weight_kg=50)
    settings = get_settings()
    expected = (
        Decimal(str(settings.delivery_base_price))
        + Decimal("10") * Decimal(str(settings.delivery_price_per_km))
        + Decimal("50") * Decimal(str(settings.delivery_price_per_kg))
    )
    assert breakdown.total_price == expected.quantize(Decimal("0.01"))
    assert breakdown.time_fee == Decimal("0")
    assert breakdown.demand_fee == Decimal("0")
    assert breakdown.surge_multiplier == 1.0


def test_legacy_formula_applies_vehicle_fee_for_non_car():
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=10, cargo_weight_kg=600, vehicle_type=VehicleType.VAN)
    settings = get_settings()
    assert breakdown.vehicle_fee == Decimal(str(settings.delivery_vehicle_fee)).quantize(
        Decimal("0.01")
    )


def test_legacy_formula_no_vehicle_fee_for_car():
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=10, cargo_weight_kg=50, vehicle_type=VehicleType.CAR)
    assert breakdown.vehicle_fee == Decimal("0.00")


# -- No-driver price-bump escalation (spec §34, §114) ------------------------


def test_no_driver_bump_compounds_and_respects_ceiling():
    service = DeliveryFeeService(db=None)
    settings = get_settings()

    request = SimpleNamespace(total_price=100_000, demand_fee=0, pricing_version=1)
    new_total = service.apply_no_driver_bump(request)
    expected_bump = round(100_000 * settings.no_driver_price_bump_percent / 100, 2)
    assert float(new_total) == 100_000 + expected_bump
    assert request.pricing_version == 2

    # A second bump compounds on the already-bumped total, not the original.
    service.apply_no_driver_bump(request)
    assert request.pricing_version == 3
    assert float(request.total_price) > 100_000 + expected_bump

    # Ceiling clamp — bumping from just under the max never exceeds it.
    near_ceiling = SimpleNamespace(
        total_price=settings.max_delivery_price - 1, demand_fee=0, pricing_version=1
    )
    service.apply_no_driver_bump(near_ceiling)
    assert float(near_ceiling.total_price) <= settings.max_delivery_price


# -- Driver payout split (spec §54-58) ---------------------------------------


def test_driver_payout_split_detailed_separates_surge_share():
    result = driver_payout_split_detailed(Decimal("100000"), Decimal("20000"))
    assert result.driver_share == result.driver_base_share + result.driver_surge_share
    assert result.platform_margin == Decimal("100000") - result.driver_share
    # base (80000) and surge (20000) each split at their own percentage.
    settings = get_settings()
    expected_base = (Decimal("80000") * Decimal(str(settings.driver_payout_percentage))).quantize(
        Decimal("0.01")
    )
    expected_surge = (
        Decimal("20000") * Decimal(str(settings.driver_surge_share_percentage))
    ).quantize(Decimal("0.01"))
    assert result.driver_base_share == expected_base
    assert result.driver_surge_share == expected_surge


def test_driver_payout_split_detailed_with_zero_surge_matches_flat_split():
    result = driver_payout_split_detailed(Decimal("100000"), Decimal("0"))
    assert result.driver_surge_share == Decimal("0.00")
    assert result.driver_share == result.driver_base_share


def test_driver_payout_split_surge_amount_never_exceeds_total():
    # A malformed/stale demand_fee larger than total_price must not produce
    # a negative base_amount or an over-100% payout.
    result = driver_payout_split_detailed(Decimal("50000"), Decimal("999999"))
    assert result.driver_base_share == Decimal("0.00")
    assert result.driver_share <= Decimal("50000")


# -- GPS anomaly detection (spec §79-80, "AI shart emas") --------------------


class _FakeDB:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)


def test_gps_no_previous_fix_is_never_an_anomaly():
    db = _FakeDB()
    GpsAnomalyDetector(db, get_settings()).check(
        driver_id="d1",
        previous=None,
        lat=41.3,
        lng=69.3,
        reported_speed_ms=None,
        now=datetime.now(UTC),
    )
    assert db.added == []


def test_gps_impossible_speed_flagged():
    now = datetime.now(UTC)
    prev = SimpleNamespace(
        latitude=41.2995, longitude=69.2401, recorded_at=now - timedelta(seconds=10)
    )
    db = _FakeDB()
    GpsAnomalyDetector(db, get_settings()).check(
        driver_id="d1", previous=prev, lat=41.75, lng=69.24, reported_speed_ms=None, now=now
    )
    assert len(db.added) == 1
    assert db.added[0].anomaly_type == GpsAnomalyType.IMPOSSIBLE_SPEED


def test_gps_location_jump_flagged_for_short_interval():
    now = datetime.now(UTC)
    prev = SimpleNamespace(
        latitude=41.2995, longitude=69.2401, recorded_at=now - timedelta(seconds=1)
    )
    db = _FakeDB()
    GpsAnomalyDetector(db, get_settings()).check(
        driver_id="d1", previous=prev, lat=41.35, lng=69.30, reported_speed_ms=None, now=now
    )
    assert len(db.added) == 1
    assert db.added[0].anomaly_type == GpsAnomalyType.LOCATION_JUMP


def test_gps_fake_stationary_flagged_despite_tiny_distance():
    now = datetime.now(UTC)
    prev = SimpleNamespace(
        latitude=41.2995, longitude=69.2401, recorded_at=now - timedelta(seconds=10)
    )
    db = _FakeDB()
    GpsAnomalyDetector(db, get_settings()).check(
        driver_id="d1", previous=prev, lat=41.29951, lng=69.24011, reported_speed_ms=8.3, now=now
    )
    assert len(db.added) == 1
    assert db.added[0].anomaly_type == GpsAnomalyType.FAKE_STATIONARY


def test_gps_plausible_move_is_not_flagged():
    now = datetime.now(UTC)
    prev = SimpleNamespace(
        latitude=41.2995, longitude=69.2401, recorded_at=now - timedelta(seconds=10)
    )
    db = _FakeDB()
    GpsAnomalyDetector(db, get_settings()).check(
        driver_id="d1", previous=prev, lat=41.2999, lng=69.2405, reported_speed_ms=5.0, now=now
    )
    assert db.added == []


# -- Routing cache (spec §69) -------------------------------------------------


class _FakeRedis:
    def __init__(self):
        self.store: dict[str, str] = {}

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value, ex=None):
        self.store[key] = value


def test_cached_routing_provider_hits_cache_on_second_call():
    redis_stub = _FakeRedis()
    cached = CachedRoutingProvider(SimpleRoutingProvider(), redis_stub, ttl_seconds=60)
    origin = RoutePoint(41.2995, 69.2401)
    destination = RoutePoint(41.3111, 69.2797)

    first = cached.get_route(origin, destination)
    assert len(redis_stub.store) == 1
    second = cached.get_route(origin, destination)
    assert first == second


# -- Driver quality score weights (spec §81-83) ------------------------------


def test_driver_quality_weights_sum_to_one():
    settings = get_settings()
    total = (
        settings.driver_quality_weight_rating
        + settings.driver_quality_weight_completion
        + settings.driver_quality_weight_acceptance
        + settings.driver_quality_weight_cancellation
        + settings.driver_quality_weight_on_time
    )
    assert abs(total - 1.0) < 1e-9


def test_driver_ranking_weights_sum_to_one():
    """Rebalanced spec §14 distribution (distance/vehicle/rating/
    acceptance/completion) — idle_time and fairness are separate,
    optional terms layered on top (fairness defaults to 0.0)."""
    settings = get_settings()
    total = (
        settings.driver_ranking_weight_distance
        + settings.driver_ranking_weight_rating
        + settings.driver_ranking_weight_acceptance
        + settings.driver_ranking_weight_vehicle_match
        + settings.driver_ranking_weight_completion
        + settings.driver_ranking_weight_idle_time
    )
    assert abs(total - 1.0) < 1e-9

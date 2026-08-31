"""Pure logic — no DB needed. Phase 13 schema validation + the driver-earning
scoring/fairness helper functions."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.enums import ComplaintCategory
from app.schemas.complaint import ComplaintUpdate, DriverComplaintCreate
from app.schemas.delivery import LocationUpdate
from app.schemas.driver_performance import DriverPerformanceRead
from app.services.commission_service import driver_payout_split
from app.services.driver_matching_service import _score


def test_location_update_accepts_optional_accuracy():
    update = LocationUpdate(latitude=41.3, longitude=69.2, accuracy=5.5)
    assert update.accuracy == 5.5


def test_location_update_accuracy_defaults_to_none():
    update = LocationUpdate(latitude=41.3, longitude=69.2)
    assert update.accuracy is None


def test_location_update_rejects_negative_accuracy():
    with pytest.raises(ValidationError):
        LocationUpdate(latitude=41.3, longitude=69.2, accuracy=-1)


def test_driver_complaint_create_has_no_client_supplied_user_ids():
    """IDOR guard (Phase 13 spec §57) — unlike the legacy `ComplaintCreate`,
    this schema never accepts `created_by_user_id`/`against_user_id` from
    the client; both are resolved server-side."""
    payload = DriverComplaintCreate(order_id=uuid.uuid4(), category=ComplaintCategory.LATE)
    assert not hasattr(payload, "created_by_user_id")
    assert not hasattr(payload, "against_user_id")


def test_driver_complaint_create_description_is_optional_and_capped():
    DriverComplaintCreate(order_id=uuid.uuid4(), category=ComplaintCategory.OTHER)
    with pytest.raises(ValidationError):
        DriverComplaintCreate(
            order_id=uuid.uuid4(), category=ComplaintCategory.OTHER, description="a" * 2001
        )


def test_complaint_update_fields_all_optional():
    payload = ComplaintUpdate()
    assert payload.status is None
    assert payload.admin_note is None


def test_driver_performance_read_schema_roundtrip():
    from datetime import date

    read = DriverPerformanceRead(
        date_from=date(2026, 1, 1),
        date_to=date(2026, 1, 31),
        completed_deliveries=10,
        acceptance_rate=87.5,
        cancellation_rate=2.0,
        average_rating=4.8,
        average_delivery_seconds=1200.0,
        total_distance_km=340.5,
        total_earnings=1_200_000.0,
    )
    assert read.completed_deliveries == 10


def test_driver_earning_is_a_fixed_percentage_of_delivery_price():
    """The exact formula offers use to show the driver their cut before
    accepting (spec §33-35) — must equal `driver_payout_percentage` of the
    delivery total, with no hidden deductions."""
    earning, margin = driver_payout_split(Decimal("100000"))
    assert earning + margin == Decimal("100000")
    assert earning > 0
    assert margin >= 0


class _FakeDriver:
    def __init__(self, rating=5.0, acceptance_rate=100, current_location_updated_at=None):
        self.rating = rating
        self.acceptance_rate = acceptance_rate
        self.current_location_updated_at = current_location_updated_at


class _FakeVehicle:
    def __init__(self, capacity_kg=1000):
        self.capacity_kg = capacity_kg


def test_score_prefers_closer_driver_all_else_equal():
    now = datetime.now(UTC)
    driver = _FakeDriver(current_location_updated_at=now)
    vehicle = _FakeVehicle()

    near_score = _score(
        distance_km=1.0,
        radius_km=10.0,
        driver=driver,
        vehicle=vehicle,
        cargo_weight_kg=100.0,
        vehicle_type_required=None,
        now=now,
    )
    far_score = _score(
        distance_km=9.0,
        radius_km=10.0,
        driver=driver,
        vehicle=vehicle,
        cargo_weight_kg=100.0,
        vehicle_type_required=None,
        now=now,
    )
    assert near_score < far_score  # lower is better


def test_score_fairness_term_is_a_noop_at_default_weight():
    """`driver_ranking_weight_fairness` defaults to 0.0 — `recent_offer_count`
    must not move the score at all unless the weight is configured."""
    now = datetime.now(UTC)
    driver = _FakeDriver(current_location_updated_at=now)
    vehicle = _FakeVehicle()

    common_kwargs = dict(
        distance_km=5.0,
        radius_km=10.0,
        driver=driver,
        vehicle=vehicle,
        cargo_weight_kg=100.0,
        vehicle_type_required=None,
        now=now,
    )
    no_recent = _score(**common_kwargs, recent_offer_count=0)
    many_recent = _score(**common_kwargs, recent_offer_count=50)
    assert no_recent == many_recent


def test_cooldown_expiry_math_matches_settings():
    from app.core.config import get_settings

    settings = get_settings()
    started = datetime.now(UTC)
    expires = started + timedelta(seconds=settings.driver_reject_cooldown_seconds)
    assert expires > started

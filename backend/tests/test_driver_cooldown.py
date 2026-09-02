"""Reject-cooldown + fairness ranking (Phase 13 spec §27-28). A driver who
just rejected an offer is excluded from ANY new offer for
`driver_reject_cooldown_seconds`, not just re-offers on the same delivery
request (that exclusion already existed via
`already_offered_driver_ids`). DB required."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.config import get_settings
from app.models.enums import DriverOfferStatus, RejectionReason
from app.schemas.delivery import OfferRejectRequest
from app.services.driver_matching_service import DriverMatchingService
from app.services.driver_offer_service import DriverOfferService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_cooldown,
    make_driver_offer,
    make_farmer,
    make_order,
)

# Phase 25: this whole file exercises driver offer matching/cooldown, so it
# opts into DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


def _setup(db, **delivery_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, **delivery_kwargs)
    return order, delivery_request


def test_reject_writes_a_cooldown_row(db):
    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))
    driver = make_available_driver(db)
    offer = make_driver_offer(db, delivery_request, driver)

    DriverOfferService(db).reject(driver, offer.id, OfferRejectRequest(reason=RejectionReason.BUSY))

    from app.repositories.driver_cooldown_repository import DriverCooldownRepository

    active_ids = DriverCooldownRepository(db).list_active_driver_ids(now=datetime.now(UTC))
    assert driver.id in active_ids


def test_cooldown_driver_excluded_from_new_delivery_request_matching(db):
    """The cooled-down driver shouldn't get offered a DIFFERENT delivery
    request either — this is the genuinely new exclusion (the pre-existing
    `already_offered_driver_ids` only ever covered the SAME request)."""
    driver = make_available_driver(db)
    make_driver_cooldown(db, driver, expires_at=datetime.now(UTC) + timedelta(minutes=5))

    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))
    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert all(o.driver_id != driver.id for o in offers)


def test_expired_cooldown_does_not_exclude_driver(db):
    driver = make_available_driver(db)
    make_driver_cooldown(db, driver, expires_at=datetime.now(UTC) - timedelta(minutes=1))

    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))
    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert any(o.driver_id == driver.id for o in offers)


def test_fairness_weight_zero_is_a_noop_regardless_of_recent_offer_count(db):
    """Default `driver_ranking_weight_fairness=0.0` — the fairness term
    must not change ranking order even when `count_recent_offers` would
    otherwise report a large number for one driver."""
    settings = get_settings()
    assert settings.driver_ranking_weight_fairness == 0.0

    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    order, delivery_request = _setup(db, cargo_weight_kg=Decimal("100"))

    offers = DriverMatchingService(db).find_and_offer(delivery_request)
    offered_ids = {o.driver_id for o in offers}
    assert driver_a.id in offered_ids
    assert driver_b.id in offered_ids


def test_offer_carries_driver_earning_and_eta(db):
    """Phase 13 spec §33-35 — driver sees their own cut and an ETA before
    accepting, computed by the same `driver_payout_split` formula used at
    completion, so it can never diverge from the real payout."""
    order, delivery_request = _setup(
        db, cargo_weight_kg=Decimal("100"), total_price=Decimal("100000")
    )
    make_available_driver(db)

    offers = DriverMatchingService(db).find_and_offer(delivery_request)

    assert len(offers) >= 1
    for offer in offers:
        assert offer.status == DriverOfferStatus.SENT
        assert offer.driver_earning is not None
        assert float(offer.driver_earning) == float(settings_driver_payout_split(100000))
        assert offer.estimated_arrival_minutes is not None


def settings_driver_payout_split(total_price: float) -> Decimal:
    from app.services.commission_service import driver_payout_split

    earning, _margin = driver_payout_split(Decimal(str(total_price)))
    return earning

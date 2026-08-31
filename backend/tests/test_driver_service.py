"""Driver status transitions + dashboard (Phase 8 spec §3-4, §39, tests
#4-6; Phase 13 spec §86 vehicle-gate addition). DB required."""

import pytest

from app.core.exceptions import (
    DriverHasActiveDeliveryError,
    DriverNotApprovedError,
    InvalidDriverStatusTransitionError,
    NoActiveVehicleError,
)
from app.models.enums import DriverStatus, VerificationStatus
from app.schemas.driver import DriverStatusUpdate
from app.services.driver_service import DriverService
from tests.factories import make_driver, make_vehicle


def test_pending_driver_cannot_go_available(db):
    driver = make_driver(db, verification_status=VerificationStatus.PENDING)
    with pytest.raises(DriverNotApprovedError):
        DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.AVAILABLE))


def test_approved_driver_can_go_available(db):
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    make_vehicle(db, driver)
    result = DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.AVAILABLE))
    assert result.status == DriverStatus.AVAILABLE


def test_approved_driver_without_a_vehicle_cannot_go_available(db):
    """Phase 13 spec §86 — the vehicle check now happens at go-online time,
    not just at offer-accept time (Phase 8)."""
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    with pytest.raises(NoActiveVehicleError):
        DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.AVAILABLE))


def test_approved_driver_with_only_an_inactive_vehicle_cannot_go_available(db):
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    make_vehicle(db, driver, is_active=False)
    with pytest.raises(NoActiveVehicleError):
        DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.AVAILABLE))


def test_available_driver_can_go_offline(db):
    driver = make_driver(
        db, verification_status=VerificationStatus.APPROVED, status=DriverStatus.AVAILABLE
    )
    result = DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.OFFLINE))
    assert result.status == DriverStatus.OFFLINE


def test_busy_driver_cannot_go_offline(db):
    driver = make_driver(db, status=DriverStatus.BUSY)
    with pytest.raises(DriverHasActiveDeliveryError):
        DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.OFFLINE))


def test_on_delivery_driver_cannot_go_offline(db):
    driver = make_driver(db, status=DriverStatus.ON_DELIVERY)
    with pytest.raises(DriverHasActiveDeliveryError):
        DriverService(db).set_status(driver, DriverStatusUpdate(status=DriverStatus.OFFLINE))


def test_service_rejects_a_direct_busy_transition_even_if_the_schema_check_is_bypassed(db):
    """Belt-and-suspenders — DriverStatusUpdate itself already rejects
    BUSY/ON_DELIVERY at the Pydantic layer (tests/test_driver_schemas.py);
    this confirms the service has its own independent check too, in case a
    caller ever constructs the payload without going through validation."""
    driver = make_driver(db)
    bypassed_payload = DriverStatusUpdate.model_construct(status=DriverStatus.BUSY)
    with pytest.raises(InvalidDriverStatusTransitionError):
        DriverService(db).set_status(driver, bypassed_payload)

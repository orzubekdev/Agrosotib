"""Pure Pydantic validation — no DB needed."""

import pytest
from pydantic import ValidationError

from app.models.enums import DriverStatus, VehicleType
from app.schemas.delivery import LocationUpdate
from app.schemas.driver import DriverStatusUpdate, VehicleCreate
from app.schemas.rating import RatingCreate


def test_driver_status_update_accepts_available():
    payload = DriverStatusUpdate(status=DriverStatus.AVAILABLE)
    assert payload.status == DriverStatus.AVAILABLE


def test_driver_status_update_accepts_offline():
    payload = DriverStatusUpdate(status=DriverStatus.OFFLINE)
    assert payload.status == DriverStatus.OFFLINE


def test_driver_status_update_rejects_busy():
    with pytest.raises(ValidationError):
        DriverStatusUpdate(status=DriverStatus.BUSY)


def test_driver_status_update_rejects_on_delivery():
    with pytest.raises(ValidationError):
        DriverStatusUpdate(status=DriverStatus.ON_DELIVERY)


def test_vehicle_create_requires_positive_capacity():
    with pytest.raises(ValidationError):
        VehicleCreate(vehicle_type=VehicleType.VAN, plate_number="01A123AA", capacity_kg=0)


def test_vehicle_create_valid():
    payload = VehicleCreate(vehicle_type=VehicleType.VAN, plate_number="01A123AA", capacity_kg=500)
    assert payload.capacity_kg == 500


def test_location_update_rejects_out_of_range_latitude():
    with pytest.raises(ValidationError):
        LocationUpdate(latitude=91, longitude=69.24)


def test_location_update_rejects_out_of_range_heading():
    with pytest.raises(ValidationError):
        LocationUpdate(latitude=41.31, longitude=69.24, heading=400)


def test_location_update_valid():
    payload = LocationUpdate(latitude=41.31, longitude=69.24, speed=20, heading=120)
    assert payload.latitude == 41.31


def test_rating_create_only_accepts_farmer_or_driver_target():
    import uuid

    with pytest.raises(ValidationError):
        RatingCreate(order_id=uuid.uuid4(), target="BUYER", rating=5)


def test_rating_create_valid():
    import uuid

    payload = RatingCreate(order_id=uuid.uuid4(), target="DRIVER", rating=5)
    assert payload.target == "DRIVER"

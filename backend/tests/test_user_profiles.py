from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.driver import Vehicle
from app.models.enums import BusinessType, UserRole, VehicleType, VerificationStatus
from tests.factories import make_buyer, make_driver, make_farmer, make_user


def test_user_creation(db):
    user = make_user(db, UserRole.BUYER, phone="+998901111111", full_name="Ali Aliyev")
    db.flush()

    assert user.id is not None
    assert user.role == UserRole.BUYER
    assert user.is_active is True
    assert user.is_verified is False


def test_user_phone_must_be_unique(db):
    make_user(db, UserRole.BUYER, phone="+998902222222")
    db.flush()

    make_user(db, UserRole.FARMER, phone="+998902222222")
    with pytest.raises(IntegrityError):
        db.flush()


def test_farmer_creation(db):
    farmer = make_farmer(db, business_name="Qibray Fermer Xo'jaligi")

    assert farmer.id is not None
    assert farmer.verification_status == VerificationStatus.PENDING
    assert farmer.user.role == UserRole.SELLER


def test_buyer_creation(db):
    buyer = make_buyer(db, company_name="Osiyo Restorani", business_type=BusinessType.RESTAURANT)

    assert buyer.id is not None
    assert buyer.business_type == BusinessType.RESTAURANT
    assert buyer.user.role == UserRole.BUYER


def test_driver_creation(db):
    driver = make_driver(db, license_number="AB1234567")

    assert driver.id is not None
    assert driver.status.name == "OFFLINE"
    assert driver.user.role == UserRole.DRIVER


def test_vehicle_capacity_must_be_positive(db):
    driver = make_driver(db)
    vehicle = Vehicle(
        driver_id=driver.id,
        vehicle_type=VehicleType.TRUCK,
        plate_number="01A777AA",
        capacity_kg=Decimal("-10"),
    )
    db.add(vehicle)

    with pytest.raises(IntegrityError):
        db.flush()


def test_vehicle_with_positive_capacity_is_created(db):
    driver = make_driver(db)
    vehicle = Vehicle(
        driver_id=driver.id,
        vehicle_type=VehicleType.VAN,
        plate_number="01B888BB",
        capacity_kg=Decimal("1500.50"),
    )
    db.add(vehicle)
    db.flush()

    assert vehicle.id is not None

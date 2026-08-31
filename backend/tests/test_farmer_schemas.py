"""Pydantic-only schema validation for the farmer module — no DB required."""

import uuid

import pytest
from pydantic import ValidationError

from app.models.enums import VerificationStatus
from app.schemas.farm import FarmCreate
from app.schemas.farmer import FarmerProfileUpdate, FarmerVerificationUpdate


def test_business_name_is_trimmed():
    payload = FarmerProfileUpdate(business_name="  Abdulloh Agro  ")
    assert payload.business_name == "Abdulloh Agro"


def test_business_name_cannot_be_only_whitespace():
    with pytest.raises(ValidationError):
        FarmerProfileUpdate(business_name="   ")


def test_business_name_min_length_enforced():
    with pytest.raises(ValidationError):
        FarmerProfileUpdate(business_name="A")


def test_business_name_max_length_enforced():
    with pytest.raises(ValidationError):
        FarmerProfileUpdate(business_name="A" * 101)


def test_description_max_length_enforced():
    with pytest.raises(ValidationError):
        FarmerProfileUpdate(description="x" * 1001)


def test_farm_create_requires_coordinates():
    with pytest.raises(ValidationError):
        FarmCreate(name="1-dala")  # latitude/longitude missing


def test_farm_create_name_is_trimmed():
    farm = FarmCreate(name="  1-dala  ", latitude=41.3, longitude=69.2)
    assert farm.name == "1-dala"


def test_farm_create_empty_name_rejected():
    with pytest.raises(ValidationError):
        FarmCreate(name="   ", latitude=41.3, longitude=69.2)


def test_verification_update_accepts_approved():
    payload = FarmerVerificationUpdate(
        status=VerificationStatus.APPROVED, note="Documents verified"
    )
    assert payload.status == VerificationStatus.APPROVED


def test_verification_update_rejects_pending():
    """PENDING isn't a decision an admin makes — only APPROVED/REJECTED."""
    with pytest.raises(ValidationError):
        FarmerVerificationUpdate(status=VerificationStatus.PENDING)


def test_farm_create_out_of_range_coordinates_pass_pydantic():
    """Range validation for lat/lng is deliberately done in FarmService (so it
    can raise INVALID_LOCATION), not here — see app/schemas/farm.py docstring."""
    farm = FarmCreate(name="Test", latitude=999, longitude=999)
    assert farm.latitude == 999


def test_public_farmer_profile_has_no_private_fields():
    from app.schemas.farmer import PublicFarmerProfileRead

    fields = set(PublicFarmerProfileRead.model_fields)
    assert "phone" not in fields
    assert "user_id" not in fields
    assert not any("balance" in f for f in fields)
    assert not any("latitude" in f or "longitude" in f for f in fields)


def test_admin_farmer_read_requires_farms_count():
    from app.schemas.farmer import AdminFarmerRead

    with pytest.raises(ValidationError):
        AdminFarmerRead(
            id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            business_name="X",
            description=None,
            phone="+998901234567",
            full_name=None,
            rating=0,
            total_sales=0,
            verification_status=VerificationStatus.PENDING,
            status="ACTIVE",
            created_at="2026-01-01T00:00:00Z",
            updated_at="2026-01-01T00:00:00Z",
            # farms_count intentionally omitted
        )

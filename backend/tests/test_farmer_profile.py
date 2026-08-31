"""Farmer's own profile — service-level (DB required, see tests/conftest.py)."""

from app.models.enums import FarmerStatus, VerificationStatus
from app.schemas.farmer import FarmerProfileUpdate
from app.services.farmer_service import FarmerService
from tests.factories import make_farmer


def test_farmer_profile_retrieve(db):
    farmer = make_farmer(db, business_name="Qibray Fermer Xo'jaligi")

    assert farmer.business_name == "Qibray Fermer Xo'jaligi"
    assert farmer.verification_status == VerificationStatus.PENDING
    assert farmer.status == FarmerStatus.ACTIVE
    assert farmer.user.phone


def test_farmer_profile_update(db):
    farmer = make_farmer(db, business_name="Old Name")
    service = FarmerService(db)

    updated = service.update_profile(
        farmer, FarmerProfileUpdate(business_name="Abdulloh Agro", description="Yangi tavsif")
    )

    assert updated.business_name == "Abdulloh Agro"
    assert updated.description == "Yangi tavsif"


def test_farmer_profile_update_cannot_touch_phone(db):
    """FarmerProfileUpdate has no `phone` field at all — the auth identity's
    phone is immutable through this endpoint (Phase 4 spec §3)."""
    assert "phone" not in FarmerProfileUpdate.model_fields


def test_farmer_profile_partial_update_leaves_other_fields_untouched(db):
    farmer = make_farmer(db, business_name="Keep Me", description="Keep this too")
    service = FarmerService(db)

    service.update_profile(farmer, FarmerProfileUpdate(description="Only description changes"))

    assert farmer.business_name == "Keep Me"
    assert farmer.description == "Only description changes"

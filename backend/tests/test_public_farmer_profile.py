"""Public (buyer-facing) farmer profile — must never leak private data
(Phase 4 spec §16, §34). DB required."""

import uuid

import pytest

from app.core.exceptions import SellerNotFoundError
from app.models.enums import VerificationStatus
from app.services.farmer_service import SellerService
from tests.factories import make_address, make_farm, make_farmer


def test_public_farmer_profile(db):
    farmer = make_farmer(
        db,
        business_name="Qibray Fermer Xo'jaligi",
        description="Pomidor va bodring",
        verification_status=VerificationStatus.APPROVED,
    )
    address = make_address(db)
    make_farm(db, farmer, address=address, name="Asosiy dala")
    address.city, address.district = "Samarqand", "Payariq"
    db.flush()

    service = SellerService(db)
    profile = service.get_public_profile(farmer.id)

    assert profile.business_name == "Qibray Fermer Xo'jaligi"
    assert profile.city == "Samarqand"
    assert profile.district == "Payariq"
    assert profile.verification_status == VerificationStatus.APPROVED


def test_public_farmer_profile_hides_private_data(db):
    farmer = make_farmer(db)
    service = SellerService(db)

    profile = service.get_public_profile(farmer.id)

    dumped = profile.model_dump()
    assert "phone" not in dumped
    assert "latitude" not in dumped
    assert "longitude" not in dumped
    assert "current_balance" not in dumped
    assert "user_id" not in dumped


def test_public_farmer_profile_without_farms_has_no_city(db):
    farmer = make_farmer(db)
    service = SellerService(db)

    profile = service.get_public_profile(farmer.id)

    assert profile.city is None
    assert profile.district is None


def test_public_farmer_profile_not_found(db):
    service = SellerService(db)

    with pytest.raises(SellerNotFoundError):
        service.get_public_profile(uuid.uuid4())

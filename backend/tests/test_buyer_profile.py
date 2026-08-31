"""Buyer's own profile — service-level (DB required)."""

from app.models.enums import BusinessType, BuyerStatus
from app.schemas.buyer import BuyerProfileUpdate
from app.services.buyer_service import BuyerService
from tests.factories import make_buyer


def test_buyer_profile_retrieve(db):
    buyer = make_buyer(db, company_name="Samarqand Osh Markazi")

    assert buyer.company_name == "Samarqand Osh Markazi"
    assert buyer.status == BuyerStatus.ACTIVE
    assert buyer.user.phone


def test_buyer_profile_update(db):
    buyer = make_buyer(db, company_name="Old Name")
    service = BuyerService(db)

    updated = service.update_profile(
        buyer,
        BuyerProfileUpdate(
            company_name="New Name", business_type=BusinessType.HOTEL, description="Updated"
        ),
    )

    assert updated.company_name == "New Name"
    assert updated.business_type == BusinessType.HOTEL
    assert updated.description == "Updated"


def test_buyer_profile_update_cannot_touch_phone(db):
    assert "phone" not in BuyerProfileUpdate.model_fields


def test_buyer_profile_partial_update_leaves_other_fields_untouched(db):
    buyer = make_buyer(db, company_name="Keep Me", tax_id="TAX123")
    service = BuyerService(db)

    service.update_profile(buyer, BuyerProfileUpdate(description="Only this changes"))

    assert buyer.company_name == "Keep Me"
    assert buyer.tax_id == "TAX123"
    assert buyer.description == "Only this changes"

"""Admin farmer management — list/filter/search/pagination, verification,
suspend/unsuspend, and the resulting audit trail (DB required)."""

from sqlalchemy import select

from app.models.admin_action import AdminAction
from app.models.enums import FarmerStatus, UserRole, VerificationStatus
from app.schemas.farmer import (
    SellerAccountStatusUpdate,
    SellerListFilters,
    SellerVerificationUpdate,
)
from app.services.farmer_service import SellerService
from tests.factories import make_farmer, make_user


def _admin_user(db):
    return make_user(db, UserRole.ADMIN)


def test_admin_farmer_list(db):
    make_farmer(db, business_name="Alpha Farm")
    make_farmer(db, business_name="Beta Farm")
    service = SellerService(db)

    items, farm_counts, total = service.admin_list(SellerListFilters(), page=1, page_size=20)

    assert total >= 2
    assert {f.business_name for f in items} >= {"Alpha Farm", "Beta Farm"}


def test_admin_farmer_list_filters_by_verification_status(db):
    make_farmer(db, verification_status=VerificationStatus.APPROVED)
    make_farmer(db, verification_status=VerificationStatus.PENDING)
    service = SellerService(db)

    items, _, total = service.admin_list(
        SellerListFilters(verification_status=VerificationStatus.APPROVED), page=1, page_size=20
    )

    assert total >= 1
    assert all(f.verification_status == VerificationStatus.APPROVED for f in items)


def test_admin_farmer_list_searches_business_name(db):
    make_farmer(db, business_name="Unique Searchable Name Xyz")
    service = SellerService(db)

    items, _, total = service.admin_list(
        SellerListFilters(search="Searchable"), page=1, page_size=20
    )

    assert total == 1
    assert items[0].business_name == "Unique Searchable Name Xyz"


def test_pagination(db):
    for i in range(5):
        make_farmer(db, business_name=f"Pagination Farm {i}")
    service = SellerService(db)

    page1, _, total1 = service.admin_list(SellerListFilters(), page=1, page_size=2)
    page2, _, total2 = service.admin_list(SellerListFilters(), page=2, page_size=2)

    assert len(page1) == 2
    assert len(page2) == 2
    assert total1 == total2
    assert {f.id for f in page1}.isdisjoint({f.id for f in page2})


def test_admin_verification_approve(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.PENDING)
    admin = _admin_user(db)
    service = SellerService(db)

    updated = service.admin_set_verification(
        admin,
        farmer.id,
        SellerVerificationUpdate(status=VerificationStatus.APPROVED, note="Documents verified"),
    )

    assert updated.verification_status == VerificationStatus.APPROVED
    actions = list(db.scalars(select(AdminAction).where(AdminAction.entity_id == farmer.id)))
    assert len(actions) == 1
    assert actions[0].action == "FARMER_VERIFICATION_APPROVED"
    assert actions[0].description == "Documents verified"
    assert actions[0].admin_user_id == admin.id


def test_admin_verification_reject(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.PENDING)
    admin = _admin_user(db)
    service = SellerService(db)

    updated = service.admin_set_verification(
        admin,
        farmer.id,
        SellerVerificationUpdate(status=VerificationStatus.REJECTED, note="Missing docs"),
    )

    assert updated.verification_status == VerificationStatus.REJECTED
    actions = list(db.scalars(select(AdminAction).where(AdminAction.entity_id == farmer.id)))
    assert actions[-1].action == "FARMER_VERIFICATION_REJECTED"


def test_admin_suspend(db):
    farmer = make_farmer(db, status=FarmerStatus.ACTIVE)
    admin = _admin_user(db)
    service = SellerService(db)

    updated = service.admin_set_status(
        admin,
        farmer.id,
        SellerAccountStatusUpdate(status=FarmerStatus.SUSPENDED, note="Policy violation"),
    )

    assert updated.status == FarmerStatus.SUSPENDED
    actions = list(db.scalars(select(AdminAction).where(AdminAction.entity_id == farmer.id)))
    assert actions[-1].action == "FARMER_STATUS_SUSPENDED"


def test_admin_unsuspend(db):
    farmer = make_farmer(db, status=FarmerStatus.SUSPENDED)
    admin = _admin_user(db)
    service = SellerService(db)

    updated = service.admin_set_status(
        admin, farmer.id, SellerAccountStatusUpdate(status=FarmerStatus.ACTIVE)
    )

    assert updated.status == FarmerStatus.ACTIVE

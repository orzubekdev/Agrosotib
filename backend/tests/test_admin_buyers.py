"""Admin buyer management — list/filter/search/pagination, status change and
the resulting audit trail (DB required)."""

from sqlalchemy import select

from app.models.admin_action import AdminAction
from app.models.enums import BusinessType, BuyerStatus, UserRole
from app.schemas.buyer import BuyerListFilters, BuyerStatusUpdate
from app.services.buyer_service import BuyerService
from tests.factories import make_buyer, make_user


def _admin_user(db):
    return make_user(db, UserRole.ADMIN)


def test_admin_buyer_list(db):
    make_buyer(db, company_name="Alpha Cafe")
    make_buyer(db, company_name="Beta Shop")
    service = BuyerService(db)

    items, total = service.admin_list(BuyerListFilters(), page=1, page_size=20)

    assert total >= 2
    assert {b.company_name for b in items} >= {"Alpha Cafe", "Beta Shop"}


def test_admin_buyer_list_filters_by_business_type(db):
    make_buyer(db, business_type=BusinessType.RESTAURANT)
    make_buyer(db, business_type=BusinessType.HOTEL)
    service = BuyerService(db)

    items, total = service.admin_list(
        BuyerListFilters(business_type=BusinessType.HOTEL), page=1, page_size=20
    )

    assert total >= 1
    assert all(b.business_type == BusinessType.HOTEL for b in items)


def test_admin_buyer_list_searches_company_name(db):
    make_buyer(db, company_name="Unique Searchable Cafe Xyz")
    service = BuyerService(db)

    items, total = service.admin_list(BuyerListFilters(search="Searchable"), page=1, page_size=20)

    assert total == 1
    assert items[0].company_name == "Unique Searchable Cafe Xyz"


def test_pagination(db):
    for i in range(5):
        make_buyer(db, company_name=f"Pagination Buyer {i}")
    service = BuyerService(db)

    page1, total1 = service.admin_list(BuyerListFilters(), page=1, page_size=2)
    page2, total2 = service.admin_list(BuyerListFilters(), page=2, page_size=2)

    assert len(page1) == 2
    assert len(page2) == 2
    assert total1 == total2
    assert {b.id for b in page1}.isdisjoint({b.id for b in page2})


def test_admin_buyer_status_suspend(db):
    buyer = make_buyer(db, status=BuyerStatus.ACTIVE)
    admin = _admin_user(db)
    service = BuyerService(db)

    updated = service.admin_set_status(
        admin, buyer.id, BuyerStatusUpdate(status=BuyerStatus.SUSPENDED, note="Policy violation")
    )

    assert updated.status == BuyerStatus.SUSPENDED
    actions = list(db.scalars(select(AdminAction).where(AdminAction.entity_id == buyer.id)))
    assert len(actions) == 1
    assert actions[0].action == "BUYER_STATUS_SUSPENDED"
    assert actions[0].admin_user_id == admin.id


def test_admin_buyer_status_unsuspend(db):
    buyer = make_buyer(db, status=BuyerStatus.SUSPENDED)
    admin = _admin_user(db)
    service = BuyerService(db)

    updated = service.admin_set_status(
        admin, buyer.id, BuyerStatusUpdate(status=BuyerStatus.ACTIVE)
    )

    assert updated.status == BuyerStatus.ACTIVE

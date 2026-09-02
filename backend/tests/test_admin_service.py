"""Generic cross-role user management + dashboard + search (Phase 11 spec
§5-9, §47, tests #4). DB required."""

import uuid

import pytest

from app.core.exceptions import UserNotFoundError
from app.models.enums import UserAccountStatus, UserRole
from app.schemas.admin import AdminUserListFilters, UserStatusUpdate
from app.services.admin_service import AdminService
from tests.factories import make_address, make_buyer, make_farmer, make_order


def test_dashboard_returns_the_expected_shape(db):
    make_buyer(db)
    make_farmer(db)
    db.commit()
    dashboard = AdminService(db).dashboard()
    assert dashboard.total_users >= 2
    assert dashboard.total_buyers >= 1
    assert dashboard.total_farmers >= 1
    assert dashboard.today_orders >= 0
    assert dashboard.pending_orders >= 0


def test_list_users_filters_by_role(db):
    make_buyer(db)
    make_farmer(db)
    db.commit()
    service = AdminService(db)
    items, total = service.list_users(
        AdminUserListFilters(role=UserRole.SELLER), page=1, page_size=20
    )
    assert total >= 1
    assert all(u.role == UserRole.SELLER for u in items)


def test_get_user_raises_when_missing(db):
    with pytest.raises(UserNotFoundError):
        AdminService(db).get_user(uuid.uuid4())


def test_set_user_status_blocks_the_account(db):
    buyer = make_buyer(db)
    db.commit()
    service = AdminService(db)
    updated = service.set_user_status(
        buyer.user_id, UserStatusUpdate(status=UserAccountStatus.BLOCKED, reason="fraud")
    )
    assert updated.status == UserAccountStatus.BLOCKED
    assert updated.status_reason == "fraud"
    assert updated.is_active is False


def test_set_user_status_back_to_active_reactivates(db):
    buyer = make_buyer(db)
    db.commit()
    service = AdminService(db)
    service.set_user_status(
        buyer.user_id, UserStatusUpdate(status=UserAccountStatus.SUSPENDED, reason="review")
    )
    reactivated = service.set_user_status(
        buyer.user_id, UserStatusUpdate(status=UserAccountStatus.ACTIVE, reason=None)
    )
    assert reactivated.is_active is True


def test_user_activity_counts_includes_order_count(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    make_order(db, buyer, farmer, address)
    db.commit()
    counts = AdminService(db).user_activity_counts(buyer.user)
    assert counts["orders_count"] == 1


def test_search_finds_a_farmer_by_business_name(db):
    farmer = make_farmer(db, business_name="Unique Farm Name XYZ")
    db.commit()
    result = AdminService(db).search("Unique Farm Name")
    assert any(f.id == farmer.id for f in result.farmers)

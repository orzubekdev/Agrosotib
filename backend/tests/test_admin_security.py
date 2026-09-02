"""HTTP-level RBAC separation across admin roles (Phase 11 spec §76, tests
#30-32) — the single most important test in this phase: a MODERATOR must
never reach finance endpoints, a FINANCE_MANAGER must never verify drivers,
a non-admin user must never reach any `/admin/*` route, and the legacy
`User(role=ADMIN)` grandfather path must keep working unchanged. DB (+
fake Redis) required.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import create_access_token, create_admin_access_token
from app.main import app
from app.models.enums import AdminRoleName, AdminUserStatus, UserRole
from tests.factories import make_admin_user, make_buyer, make_driver, make_user


def client(db, fake_redis):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_redis] = lambda: fake_redis
    return TestClient(app)


def _admin_headers(admin_user, role_name: AdminRoleName) -> dict:
    token = create_admin_access_token(admin_user.id, role_name.value)
    return {"Authorization": f"Bearer {token.token}"}


def _legacy_admin_headers(user) -> dict:
    token = create_access_token(user.id, "ADMIN")
    return {"Authorization": f"Bearer {token.token}"}


def test_non_admin_user_cannot_reach_admin_dashboard(db, fake_redis):
    buyer = make_buyer(db)
    db.commit()
    token = create_access_token(buyer.user.id, "BUYER")
    c = client(db, fake_redis)
    resp = c.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {token.token}"})
    assert resp.status_code == 403
    app.dependency_overrides.clear()


def test_unauthenticated_request_is_rejected(db, fake_redis):
    c = client(db, fake_redis)
    resp = c.get("/api/v1/admin/dashboard")
    assert resp.status_code == 401
    app.dependency_overrides.clear()


def test_moderator_cannot_read_payments(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.MODERATOR)
    db.commit()
    c = client(db, fake_redis)
    resp = c.get(
        "/api/v1/admin/payments", headers=_admin_headers(admin_user, AdminRoleName.MODERATOR)
    )
    assert resp.status_code == 403
    app.dependency_overrides.clear()


def test_moderator_can_read_products_for_moderation(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.MODERATOR)
    db.commit()
    c = client(db, fake_redis)
    resp = c.get(
        "/api/v1/admin/products", headers=_admin_headers(admin_user, AdminRoleName.MODERATOR)
    )
    assert resp.status_code == 200
    app.dependency_overrides.clear()


# Phase 25: /admin/drivers/* 404s ahead of the RBAC check when the flag is
# off (default) — these two tests are specifically about the RBAC check, so
# they need the flag on to reach it.
@pytest.mark.usefixtures("driver_logistics_enabled")
def test_finance_manager_cannot_verify_drivers(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.FINANCE_MANAGER)
    driver = make_driver(db)
    db.commit()
    c = client(db, fake_redis)
    resp = c.patch(
        f"/api/v1/admin/drivers/{driver.id}/verification",
        json={"status": "APPROVED"},
        headers=_admin_headers(admin_user, AdminRoleName.FINANCE_MANAGER),
    )
    assert resp.status_code == 403
    app.dependency_overrides.clear()


def test_finance_manager_can_read_payments(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.FINANCE_MANAGER)
    db.commit()
    c = client(db, fake_redis)
    resp = c.get(
        "/api/v1/admin/payments",
        headers=_admin_headers(admin_user, AdminRoleName.FINANCE_MANAGER),
    )
    assert resp.status_code == 200
    app.dependency_overrides.clear()


def test_logistics_manager_cannot_manage_refunds(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.LOGISTICS_MANAGER)
    db.commit()
    c = client(db, fake_redis)
    resp = c.get(
        "/api/v1/admin/refunds",
        headers=_admin_headers(admin_user, AdminRoleName.LOGISTICS_MANAGER),
    )
    assert resp.status_code == 403
    app.dependency_overrides.clear()


@pytest.mark.usefixtures("driver_logistics_enabled")
def test_logistics_manager_can_verify_drivers(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.LOGISTICS_MANAGER)
    driver = make_driver(db)
    db.commit()
    c = client(db, fake_redis)
    resp = c.patch(
        f"/api/v1/admin/drivers/{driver.id}/verification",
        json={"status": "APPROVED"},
        headers=_admin_headers(admin_user, AdminRoleName.LOGISTICS_MANAGER),
    )
    assert resp.status_code == 200
    app.dependency_overrides.clear()


def test_support_manager_cannot_read_analytics(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPPORT_MANAGER)
    db.commit()
    c = client(db, fake_redis)
    resp = c.get(
        "/api/v1/admin/analytics/sales",
        headers=_admin_headers(admin_user, AdminRoleName.SUPPORT_MANAGER),
    )
    assert resp.status_code == 403
    app.dependency_overrides.clear()


def test_super_admin_can_reach_everything(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    db.commit()
    c = client(db, fake_redis)
    headers = _admin_headers(admin_user, AdminRoleName.SUPER_ADMIN)
    assert c.get("/api/v1/admin/payments", headers=headers).status_code == 200
    assert c.get("/api/v1/admin/products", headers=headers).status_code == 200
    assert c.get("/api/v1/admin/dashboard", headers=headers).status_code == 200
    app.dependency_overrides.clear()


def test_legacy_admin_user_role_still_has_full_access(db, fake_redis):
    """The pre-Phase-11 grandfather path (backward compatibility) — a plain
    `User(role=ADMIN)` regular-access token must keep working on every
    admin endpoint exactly as it did before this phase, including ones
    gated by a permission it was never explicitly granted."""
    legacy_admin = make_user(db, UserRole.ADMIN)
    db.commit()
    c = client(db, fake_redis)
    headers = _legacy_admin_headers(legacy_admin)
    assert c.get("/api/v1/admin/payments", headers=headers).status_code == 200
    assert c.get("/api/v1/admin/dashboard", headers=headers).status_code == 200
    assert c.get("/api/v1/admin/refunds", headers=headers).status_code == 200
    app.dependency_overrides.clear()


def test_blocked_admin_account_is_rejected(db, fake_redis):
    admin_user = make_admin_user(
        db, role_name=AdminRoleName.SUPER_ADMIN, status=AdminUserStatus.BLOCKED
    )
    db.commit()
    c = client(db, fake_redis)
    resp = c.get(
        "/api/v1/admin/dashboard",
        headers=_admin_headers(admin_user, AdminRoleName.SUPER_ADMIN),
    )
    assert resp.status_code == 403
    app.dependency_overrides.clear()

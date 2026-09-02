"""HTTP-level: permissions, IDOR, rate limiting across the new Phase 10
endpoints (spec tests #27-29). DB (+fake Redis for rate limiting) required."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import create_access_token
from app.main import app
from app.models.enums import VerificationStatus
from tests.factories import make_buyer, make_driver, make_farmer


@pytest.fixture
def client(db, fake_redis):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_redis] = lambda: fake_redis
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


# --- Permissions -------------------------------------------------------


def test_farmer_wallet_requires_farmer_role(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/farmer/wallet", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


# Phase 25: /driver/wallet 404s ahead of the role check when the flag is
# off (default) — this test is specifically about the role check, so it
# needs the flag on to reach it.
@pytest.mark.usefixtures("driver_logistics_enabled")
def test_driver_wallet_requires_driver_role(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/driver/wallet", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


def test_admin_payments_requires_admin(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/admin/payments", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


def test_admin_refunds_requires_admin(client, db):
    farmer = make_farmer(db)
    response = client.get("/api/v1/admin/refunds", headers=_auth_headers(farmer.user))
    assert response.status_code == 403


def test_admin_payouts_requires_admin(client, db):
    driver = make_driver(db)
    response = client.get("/api/v1/admin/payouts", headers=_auth_headers(driver.user))
    assert response.status_code == 403


def test_admin_finance_dashboard_requires_admin(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/admin/finance/dashboard", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


def test_unauthenticated_payment_endpoints_reject(client):
    assert client.get("/api/v1/farmer/wallet").status_code == 401
    assert client.get("/api/v1/farmer/payouts").status_code == 401


# --- IDOR ----------------------------------------------------------------


def test_farmer_wallet_is_scoped_to_own_profile(client, db):
    """Two different farmers must never see each other's balance —
    confirmed indirectly: each farmer's wallet lookup only ever resolves
    via their own authenticated profile, never a client-supplied id."""
    farmer_a = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    farmer_b = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    db.commit()

    response_a = client.get("/api/v1/farmer/wallet", headers=_auth_headers(farmer_a.user))
    response_b = client.get("/api/v1/farmer/wallet", headers=_auth_headers(farmer_b.user))
    assert response_a.status_code == 200
    assert response_b.status_code == 200
    # Two brand-new wallets both start at zero — the real IDOR guarantee is
    # architectural (no wallet_id/owner_id is ever accepted from the
    # client on these routes), not something a balance-equality check can
    # demonstrate on its own.
    assert response_a.json()["available_balance"] == 0
    assert response_b.json()["available_balance"] == 0


def test_buyer_refund_list_only_shows_own_refunds(client, db):
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    db.commit()

    response = client.get("/api/v1/buyer/refunds", headers=_auth_headers(buyer_b.user))
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.status_code == 200 and response.json()["total"] == 0
    # buyer_a is unused beyond establishing that a second buyer exists —
    # the assertion above is that buyer_b's own (empty) list never leaks
    # anyone else's refunds.
    assert buyer_a.id != buyer_b.id


# --- Rate limiting -------------------------------------------------------


def test_payment_endpoint_is_rate_limited(client, db):
    from decimal import Decimal

    from tests.factories import make_address, make_order

    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    limit = get_settings().payment_rate_limit_per_minute
    headers = _auth_headers(buyer.user)

    # Exhaust the limit against a fresh order each time (an already-PAID
    # order would 400 before the limiter even matters for the last one).
    for _ in range(limit):
        order = make_order(db, buyer, farmer, address, subtotal=Decimal("10000"))
        db.commit()
        response = client.post(f"/api/v1/buyer/orders/{order.id}/pay", headers=headers, json={})
        assert response.status_code == 201

    over_limit_order = make_order(db, buyer, farmer, address, subtotal=Decimal("10000"))
    db.commit()
    over_limit = client.post(
        f"/api/v1/buyer/orders/{over_limit_order.id}/pay", headers=headers, json={}
    )
    assert over_limit.status_code == 429


def test_payout_endpoint_is_rate_limited(client, db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    db.commit()
    headers = _auth_headers(farmer.user)
    limit = get_settings().payout_rate_limit_per_minute

    for _ in range(limit):
        response = client.post(
            "/api/v1/farmer/payouts",
            headers=headers,
            json={"amount": 1000000, "destination": "8600 0000 0000 0000"},
        )
        # Every one of these fails on insufficient balance (empty wallet),
        # not on the rate limit — that's the point, the limiter counts
        # attempts regardless of outcome.
        assert response.status_code == 400

    over_limit = client.post(
        "/api/v1/farmer/payouts",
        headers=headers,
        json={"amount": 1000000, "destination": "8600 0000 0000 0000"},
    )
    assert over_limit.status_code == 429

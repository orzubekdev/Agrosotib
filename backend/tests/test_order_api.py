"""HTTP-level checkout/order/payment endpoint tests — routing, auth,
ownership/IDOR, and the full checkout->pay->accept->ready flow end to end
(Phase 7 spec tests #29-31, #48). DB required."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import VerificationStatus
from tests.factories import (
    make_address,
    make_buyer,
    make_driver,
    make_farm,
    make_farmer,
    make_product,
)


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def _approved_farmer(db, **kwargs):
    return make_farmer(db, verification_status=VerificationStatus.APPROVED, **kwargs)


def _seed_cart(client, db, buyer, farmer, **product_kwargs):
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id, **product_kwargs)
    response = client.post(
        "/api/v1/buyer/cart/items",
        json={"product_id": str(product.id), "quantity": 20},
        headers=_auth_headers(buyer.user),
    )
    assert response.status_code == 201, response.text
    return product


def test_checkout_requires_authentication(client):
    response = client.post("/api/v1/buyer/checkout", json={"delivery_method": "PICKUP"})
    assert response.status_code == 401


def test_checkout_with_empty_cart_returns_cart_empty(client, db):
    buyer = make_buyer(db)
    response = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer.user),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CART_EMPTY"


def test_checkout_over_http_creates_order_group(client, db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    _seed_cart(client, db, buyer, farmer, available_quantity=Decimal("100"))

    response = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer.user),
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(body["orders"]) == 1
    assert body["orders"][0]["status"] == "PENDING"
    assert body["status"] == "PENDING"


def test_idempotency_key_returns_same_group_over_http(client, db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    _seed_cart(client, db, buyer, farmer, available_quantity=Decimal("100"))
    headers = {**_auth_headers(buyer.user), "Idempotency-Key": "retry-key-1"}

    first = client.post(
        "/api/v1/buyer/checkout", json={"delivery_method": "PICKUP"}, headers=headers
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/buyer/checkout", json={"delivery_method": "PICKUP"}, headers=headers
    )
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]


def test_full_order_lifecycle_over_http(client, db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    _seed_cart(client, db, buyer, farmer, available_quantity=Decimal("100"))
    buyer_headers = _auth_headers(buyer.user)
    farmer_headers = _auth_headers(farmer.user)

    checkout = client.post(
        "/api/v1/buyer/checkout", json={"delivery_method": "PICKUP"}, headers=buyer_headers
    )
    order_id = checkout.json()["orders"][0]["id"]

    pay = client.post(f"/api/v1/buyer/orders/{order_id}/pay", headers=buyer_headers)
    assert pay.status_code == 201, pay.text
    assert pay.json()["status"] == "PAID"

    order_detail = client.get(f"/api/v1/buyer/orders/{order_id}", headers=buyer_headers)
    assert order_detail.json()["status"] == "CONFIRMED"

    accept = client.post(f"/api/v1/farmer/orders/{order_id}/accept", headers=farmer_headers)
    assert accept.status_code == 200, accept.text
    assert accept.json()["status"] == "FARMER_ACCEPTED"

    preparing = client.post(f"/api/v1/farmer/orders/{order_id}/preparing", headers=farmer_headers)
    assert preparing.json()["status"] == "PREPARING"

    ready = client.post(f"/api/v1/farmer/orders/{order_id}/ready", headers=farmer_headers)
    assert ready.json()["status"] == "READY_FOR_PICKUP"


def test_farmer_reject_over_http_restocks(client, db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    product = _seed_cart(client, db, buyer, farmer, available_quantity=Decimal("100"))
    checkout = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer.user),
    )
    order_id = checkout.json()["orders"][0]["id"]

    reject = client.post(
        f"/api/v1/farmer/orders/{order_id}/reject",
        json={"reason": "PRODUCT_UNAVAILABLE"},
        headers=_auth_headers(farmer.user),
    )
    assert reject.status_code == 200, reject.text
    assert reject.json()["status"] == "CANCELLED"

    db.refresh(product)
    assert product.available_quantity == Decimal("100.00")


def test_buyer_cancel_over_http(client, db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    _seed_cart(client, db, buyer, farmer, available_quantity=Decimal("100"))
    checkout = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer.user),
    )
    order_id = checkout.json()["orders"][0]["id"]

    cancel = client.post(
        f"/api/v1/buyer/orders/{order_id}/cancel",
        json={"reason": "CUSTOMER_CHANGED_MIND"},
        headers=_auth_headers(buyer.user),
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "CANCELLED"


def test_buyer_cannot_view_another_buyers_order(client, db):
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    farmer = _approved_farmer(db)
    _seed_cart(client, db, buyer_a, farmer, available_quantity=Decimal("100"))
    checkout = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer_a.user),
    )
    order_id = checkout.json()["orders"][0]["id"]

    response = client.get(f"/api/v1/buyer/orders/{order_id}", headers=_auth_headers(buyer_b.user))
    assert response.status_code == 404  # ownership hides existence entirely (no IDOR leak)


def test_farmer_cannot_view_another_farmers_order(client, db):
    buyer = make_buyer(db)
    farmer_a = _approved_farmer(db)
    farmer_b = _approved_farmer(db)
    _seed_cart(client, db, buyer, farmer_a, available_quantity=Decimal("100"))
    checkout = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer.user),
    )
    order_id = checkout.json()["orders"][0]["id"]

    response = client.get(f"/api/v1/farmer/orders/{order_id}", headers=_auth_headers(farmer_b.user))
    assert response.status_code == 404


def test_buyer_blocked_from_farmer_orders_endpoint(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/farmer/orders", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


def test_driver_blocked_from_buyer_checkout(client, db):
    driver = make_driver(db)
    response = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(driver.user),
    )
    assert response.status_code == 403


def test_payment_amount_is_never_read_from_the_client(client, db):
    """The pay endpoint's request has no amount field at all — there is
    nothing for the client to lie about (spec §29)."""
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    _seed_cart(client, db, buyer, farmer, price=Decimal("8000"), available_quantity=Decimal("100"))
    checkout = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer.user),
    )
    order_id = checkout.json()["orders"][0]["id"]
    expected_total = checkout.json()["orders"][0]["total_amount"]

    pay = client.post(
        f"/api/v1/buyer/orders/{order_id}/pay",
        json={"amount": 1},  # extra/unexpected field — ignored by the schema
        headers=_auth_headers(buyer.user),
    )
    assert pay.status_code == 201
    assert pay.json()["amount"] == expected_total

"""Phase 25 (driver/logistics dormancy) coverage.

Structured to match the phase's own checklist: FLAG OFF (driver endpoints/
registration/tracking/payouts unavailable) / NORMAL MARKETPLACE (buyer,
seller, orders keep working) / FLAG ON (existing driver system still there).
"""

import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import DriverLogisticsDisabledError
from app.core.security import create_access_token
from app.main import app
from app.models.enums import DeliveryMethod, OrderStatus, ProductUnit, UserRole, VerificationStatus
from app.schemas.auth import SelectRoleRequest, selectable_roles
from app.schemas.checkout import CheckoutRequest
from app.schemas.product import ProductCreate
from app.services.admin_service import AdminService
from app.services.checkout_service import CheckoutService
from app.services.order_service import OrderService
from app.services.order_status_service import OrderStatusService
from app.services.product_service import ProductService
from app.services.websocket_service import WebSocketService
from tests.factories import (
    make_address,
    make_buyer,
    make_cart_item,
    make_category,
    make_delivery_request,
    make_driver,
    make_farmer,
    make_order,
    make_product,
    make_user,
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


@pytest.fixture(autouse=True)
def _flag_off_by_default(monkeypatch):
    """Every test in this file starts from the real default (false) unless
    it explicitly opts into the "FLAG ON" fixture below — belt-and-braces
    against test-order leakage, even though get_settings() already defaults
    to False."""
    monkeypatch.setattr(get_settings(), "driver_logistics_enabled", False)


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "driver_logistics_enabled", True)


# --- FLAG OFF: driver endpoints unavailable -------------------------------


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/driver/profile"),
        ("GET", "/api/v1/driver/offers"),
        ("GET", "/api/v1/driver/vehicles"),
        ("POST", "/api/v1/driver/deliveries/11111111-1111-1111-1111-111111111111/arrived"),
        ("GET", "/api/v1/driver/current-delivery"),
        ("GET", "/api/v1/driver/analytics"),
        ("GET", "/api/v1/driver/wallet"),
        ("GET", "/api/v1/driver/payouts"),
        ("GET", "/api/v1/admin/drivers"),
        ("GET", "/api/v1/admin/deliveries"),
        ("GET", "/api/v1/admin/dispatch/overview"),
        ("GET", "/api/v1/admin/realtime"),
        ("GET", "/api/v1/admin/analytics/drivers"),
        ("GET", "/api/v1/admin/analytics/logistics"),
        ("GET", "/api/v1/admin/analytics/leaderboard/drivers"),
        ("GET", "/api/v1/admin/analytics/driver-supply-map"),
        ("POST", "/api/v1/admin/pricing/simulate-dispatch"),
    ],
)
def test_driver_endpoints_404_when_flag_off_unauthenticated(client, method, path):
    """No auth header at all — confirms the gate fires before any auth
    check, so an unauthenticated caller learns nothing about whether the
    route even exists."""
    response = client.request(method, path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DRIVER_LOGISTICS_DISABLED"


def test_driver_own_endpoint_404_for_a_real_driver(client, db):
    """Even an actual, already-registered driver gets 404, not 403 —
    the feature isn't "forbidden to you," it isn't live."""
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    response = client.get("/api/v1/driver/profile", headers=_auth_headers(driver.user))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DRIVER_LOGISTICS_DISABLED"


def test_driver_endpoint_404_for_buyer(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/driver/offers", headers=_auth_headers(buyer.user))
    assert response.status_code == 404


def test_driver_endpoint_404_for_seller(client, db):
    farmer = make_farmer(db)
    response = client.get("/api/v1/driver/wallet", headers=_auth_headers(farmer.user))
    assert response.status_code == 404


def test_admin_driver_endpoint_404_for_admin(client, db):
    admin = make_user(db, UserRole.ADMIN)
    response = client.get("/api/v1/admin/drivers", headers=_auth_headers(admin))
    assert response.status_code == 404


def test_driver_location_and_retry_endpoints_404(client, db):
    buyer = make_buyer(db)

    response = client.get(
        f"/api/v1/buyer/orders/{uuid.uuid4()}/driver-location", headers=_auth_headers(buyer.user)
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DRIVER_LOGISTICS_DISABLED"

    response = client.post(
        f"/api/v1/buyer/orders/{uuid.uuid4()}/retry-driver-search",
        headers=_auth_headers(buyer.user),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DRIVER_LOGISTICS_DISABLED"


# --- FLAG OFF: driver registration unavailable ----------------------------


def test_driver_not_in_selectable_roles_when_flag_off():
    assert "DRIVER" not in [r.value for r in selectable_roles()]


def test_select_role_driver_rejected_when_flag_off():
    with pytest.raises(ValueError):
        SelectRoleRequest(role="DRIVER", license_number="AB1234567")


def test_roles_endpoint_excludes_driver_when_flag_off(client):
    response = client.get("/api/v1/auth/roles")
    assert response.status_code == 200
    assert "DRIVER" not in response.json()["roles"]


# --- FLAG OFF: delivery assignment / order system doesn't need a driver --


def test_checkout_rejects_driver_delivery_method_when_flag_off(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product = make_product(db, farmer, category, delivery_available=True)
    make_cart_item(db, buyer, product)
    address = make_address(db, buyer.user)

    with pytest.raises(DriverLogisticsDisabledError):
        CheckoutService(db).checkout(
            buyer,
            CheckoutRequest(delivery_method=DeliveryMethod.AGROSOTIB_DRIVER, address_id=address.id),
        )


def test_checkout_with_pickup_still_works_when_flag_off(db):
    """The core BUYER -> ORDER -> PAYMENT -> SELLER flow doesn't need a
    driver — pickup checkout must keep working exactly as always."""
    buyer = make_buyer(db)
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    make_address(db, farmer.user)
    category = make_category(db)
    product = make_product(db, farmer, category, pickup_available=True)
    make_cart_item(db, buyer, product)

    order_group = CheckoutService(db).checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP, address_id=None)
    )

    assert order_group.id is not None
    assert order_group.orders[0].delivery_method == DeliveryMethod.PICKUP


def test_websocket_cannot_subscribe_to_driver_or_delivery_channels_when_flag_off(db):
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    service = WebSocketService(db)
    assert service.can_subscribe(driver.user, f"driver:{driver.id}") is False


def test_websocket_admin_also_cannot_subscribe_to_driver_channel_when_flag_off(db):
    admin = make_user(db, UserRole.ADMIN)
    service = WebSocketService(db)
    assert service.can_subscribe(admin, f"driver:{uuid.uuid4()}") is False


def test_mark_ready_does_not_start_driver_search_for_a_pre_existing_driver_order(db):
    """Checkout blocks new AGROSOTIB_DRIVER orders while the flag is off, so
    the only way an order can still have that delivery method is one created
    before the flag was disabled. Farmer marking it ready must not kick off
    a live driver search for it — it just sits at READY_FOR_PICKUP instead of
    transitioning to DRIVER_SEARCHING."""
    buyer = make_buyer(db)
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    address = make_address(db)
    order = make_order(
        db, buyer, farmer, address, delivery_method=DeliveryMethod.AGROSOTIB_DRIVER
    )
    make_delivery_request(db, order)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.FARMER_ACCEPTED, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.PREPARING, changed_by_user_id=None)

    result = OrderService(db).mark_ready(farmer, order.id)

    assert result.status == OrderStatus.READY_FOR_PICKUP
    db.refresh(order)
    assert order.status == OrderStatus.READY_FOR_PICKUP


def test_admin_dashboard_zeroes_out_driver_figures_when_flag_off(db):
    dashboard = AdminService(db).dashboard()
    assert dashboard.active_drivers == 0
    assert dashboard.active_deliveries == 0
    assert dashboard.today_deliveries == 0


def test_admin_search_omits_drivers_when_flag_off(db):
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    result = AdminService(db).search(driver.user.phone)
    assert result.drivers == []


# --- FLAG OFF: driver payouts unavailable ---------------------------------


def test_driver_payout_request_404_when_flag_off(client, db):
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    response = client.post(
        "/api/v1/driver/payouts",
        json={"amount": 10000, "destination": "8600 0000 0000 0000"},
        headers=_auth_headers(driver.user),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DRIVER_LOGISTICS_DISABLED"


# --- NORMAL MARKETPLACE: buyer/seller/product/order keep working --------


def test_seller_can_still_create_products_when_flag_off(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product = ProductService(db).create(
        farmer,
        ProductCreate(
            name="Pomidor",
            category_id=category.id,
            price=Decimal("8000"),
            unit=ProductUnit.KG,
            available_quantity=100,
            minimum_order_quantity=10,
        ),
    )
    assert product.id is not None


def test_buyer_can_still_checkout_over_http_when_flag_off(client, db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    make_address(db, farmer.user)
    category = make_category(db)
    product = make_product(db, farmer, category, pickup_available=True)
    buyer = make_buyer(db)
    make_cart_item(db, buyer, product)
    db.commit()

    response = client.post(
        "/api/v1/buyer/checkout",
        json={"delivery_method": "PICKUP"},
        headers=_auth_headers(buyer.user),
    )
    assert response.status_code == 201, response.text


def test_farmer_endpoints_unaffected_by_driver_flag(client, db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    response = client.get("/api/v1/farmer/profile", headers=_auth_headers(farmer.user))
    assert response.status_code == 200


def test_admin_products_endpoint_unaffected_by_driver_flag(client, db):
    admin = make_user(db, UserRole.ADMIN)
    response = client.get("/api/v1/admin/products", headers=_auth_headers(admin))
    assert response.status_code == 200


# --- FLAG ON: existing driver system still works, no rebuild needed ------


def test_driver_endpoint_works_when_flag_enabled(client, db, flag_on):
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    response = client.get("/api/v1/driver/profile", headers=_auth_headers(driver.user))
    assert response.status_code == 200


def test_driver_selectable_when_flag_enabled(flag_on):
    assert "DRIVER" in [r.value for r in selectable_roles()]
    payload = SelectRoleRequest(role="DRIVER", license_number="AB1234567")
    assert payload.role.value == "DRIVER"


def test_websocket_driver_channel_allowed_when_flag_enabled(db, flag_on):
    driver = make_driver(db, verification_status=VerificationStatus.APPROVED)
    service = WebSocketService(db)
    assert service.can_subscribe(driver.user, f"driver:{driver.id}") is True

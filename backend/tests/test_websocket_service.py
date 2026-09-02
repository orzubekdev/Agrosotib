"""WebSocket channel authorization (Phase 9 spec §10-12, tests #8-9, #12,
#29 IDOR protection). DB required."""

import uuid

import pytest

from app.models.enums import DeliveryRequestStatus, UserRole
from app.services.websocket_service import WebSocketService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_assignment,
    make_farmer,
    make_order,
    make_user,
)


def _order(db, **kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    return make_order(db, buyer, farmer, pickup, **kwargs), buyer, farmer


def test_buyer_can_subscribe_to_own_order(db):
    order, buyer, _farmer = _order(db)
    service = WebSocketService(db)
    assert service.can_subscribe(buyer.user, f"order:{order.id}") is True


def test_buyer_cannot_subscribe_to_someone_elses_order(db):
    order, _buyer, _farmer = _order(db)
    other_buyer = make_buyer(db)
    service = WebSocketService(db)
    assert service.can_subscribe(other_buyer.user, f"order:{order.id}") is False


def test_farmer_can_subscribe_to_own_order(db):
    order, _buyer, farmer = _order(db)
    service = WebSocketService(db)
    assert service.can_subscribe(farmer.user, f"order:{order.id}") is True


# Phase 25: the "delivery:"/"driver:" channels are gated off by default
# (DRIVER_LOGISTICS_ENABLED=false) — these three tests need it on, unlike the
# rest of this file which only touches "order:" channels.
@pytest.mark.usefixtures("driver_logistics_enabled")
def test_assigned_driver_can_subscribe_to_order_and_delivery_channel(db):
    order, _buyer, _farmer = _order(db)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    driver = make_available_driver(db)
    make_driver_assignment(db, delivery_request, driver)

    service = WebSocketService(db)
    assert service.can_subscribe(driver.user, f"order:{order.id}") is True
    assert service.can_subscribe(driver.user, f"delivery:{delivery_request.id}") is True


def test_unassigned_driver_cannot_subscribe_to_delivery_channel(db):
    order, _buyer, _farmer = _order(db)
    delivery_request = make_delivery_request(db, order)
    unrelated_driver = make_available_driver(db)

    service = WebSocketService(db)
    assert service.can_subscribe(unrelated_driver.user, f"delivery:{delivery_request.id}") is False


@pytest.mark.usefixtures("driver_logistics_enabled")
def test_driver_channel_allows_only_the_driver_themselves(db):
    driver_a = make_available_driver(db)
    driver_b = make_available_driver(db)
    service = WebSocketService(db)
    assert service.can_subscribe(driver_a.user, f"driver:{driver_a.id}") is True
    assert service.can_subscribe(driver_b.user, f"driver:{driver_a.id}") is False


@pytest.mark.usefixtures("driver_logistics_enabled")
def test_admin_can_subscribe_to_any_order_or_driver_channel(db):
    order, _buyer, _farmer = _order(db)
    driver = make_available_driver(db)
    admin = make_user(db, UserRole.ADMIN)

    service = WebSocketService(db)
    assert service.can_subscribe(admin, f"order:{order.id}") is True
    assert service.can_subscribe(admin, f"driver:{driver.id}") is True


def test_nonexistent_order_channel_is_denied(db):
    buyer = make_buyer(db)
    service = WebSocketService(db)
    assert service.can_subscribe(buyer.user, f"order:{uuid.uuid4()}") is False

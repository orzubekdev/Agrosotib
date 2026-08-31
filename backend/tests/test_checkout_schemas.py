"""Pure Pydantic validation — no DB needed (mirrors tests/test_schemas.py)."""

import uuid

import pytest
from pydantic import ValidationError

from app.models.enums import CancellationReason, DeliveryMethod
from app.schemas.checkout import CheckoutRequest
from app.schemas.order import OrderCancelRequest, OrderRejectRequest


def test_checkout_request_pickup_needs_no_address():
    payload = CheckoutRequest(delivery_method=DeliveryMethod.PICKUP)
    assert payload.address_id is None


def test_checkout_request_accepts_address_for_driver_delivery():
    address_id = uuid.uuid4()
    payload = CheckoutRequest(
        address_id=address_id, delivery_method=DeliveryMethod.AGROSOTIB_DRIVER
    )
    assert payload.address_id == address_id


def test_buyer_cancel_accepts_a_buyer_reason():
    payload = OrderCancelRequest(reason=CancellationReason.CUSTOMER_CHANGED_MIND)
    assert payload.reason == CancellationReason.CUSTOMER_CHANGED_MIND


def test_buyer_cancel_rejects_a_farmer_only_reason():
    with pytest.raises(ValidationError):
        OrderCancelRequest(reason=CancellationReason.TOO_LARGE)


def test_farmer_reject_accepts_a_farmer_reason():
    payload = OrderRejectRequest(reason=CancellationReason.PRODUCT_UNAVAILABLE)
    assert payload.reason == CancellationReason.PRODUCT_UNAVAILABLE


def test_farmer_reject_rejects_a_buyer_only_reason():
    with pytest.raises(ValidationError):
        OrderRejectRequest(reason=CancellationReason.DELIVERY_PROBLEM)


def test_both_reject_reasons_accept_other():
    OrderCancelRequest(reason=CancellationReason.OTHER)
    OrderRejectRequest(reason=CancellationReason.OTHER)

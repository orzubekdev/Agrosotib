"""Pure logic — no DB needed. MockPaymentProvider test scenarios (Phase 10
spec §66, test #1 payment creation architecture)."""

from app.models.enums import PaymentStatus
from app.services.payment_provider import MockPaymentProvider


def test_default_scenario_succeeds():
    result = MockPaymentProvider().create_payment(payment=None)
    assert result.success is True
    assert result.status == PaymentStatus.PAID
    assert result.provider_payment_id.startswith("MOCK-")


def test_test_failed_scenario():
    result = MockPaymentProvider().create_payment(payment=None, test_scenario="TEST_FAILED")
    assert result.success is False
    assert result.status == PaymentStatus.FAILED


def test_test_pending_scenario():
    result = MockPaymentProvider().create_payment(payment=None, test_scenario="TEST_PENDING")
    assert result.success is True
    assert result.status == PaymentStatus.PROCESSING


def test_test_success_scenario_is_same_as_default():
    result = MockPaymentProvider().create_payment(payment=None, test_scenario="TEST_SUCCESS")
    assert result.success is True
    assert result.status == PaymentStatus.PAID


def test_should_fail_callable_still_works():
    provider = MockPaymentProvider(should_fail=lambda payment: True)
    result = provider.create_payment(payment=None)
    assert result.success is False


def test_refund_payment_always_succeeds_in_mock():
    result = MockPaymentProvider().refund_payment(payment=None, amount=1000)
    assert result.success is True
    assert result.provider_payment_id.startswith("MOCK-REFUND-")

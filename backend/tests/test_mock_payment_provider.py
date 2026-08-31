"""Pure logic — no DB needed. MockPaymentProvider never touches the
database itself (Phase 7 spec §26, Phase 10 spec §7 renames/extends this
interface — `check_payment`->`get_payment_status`, `provider_transaction_id`
->`provider_payment_id`, `refund_payment` now takes an explicit amount —
tests #1, #19-20)."""

import uuid
from decimal import Decimal

from app.models.enums import PaymentProviderName, PaymentStatus
from app.models.payment import Payment
from app.services.payment_service import MockPaymentProvider


def _payment(**kwargs) -> Payment:
    return Payment(
        order_id=uuid.uuid4(),
        buyer_id=uuid.uuid4(),
        amount=Decimal("100000"),
        provider=PaymentProviderName.MOCK,
        status=kwargs.pop("status", PaymentStatus.PENDING),
        **kwargs,
    )


def test_create_payment_succeeds_by_default():
    result = MockPaymentProvider().create_payment(_payment())
    assert result.success is True
    assert result.provider_payment_id.startswith("MOCK-")
    assert result.status == PaymentStatus.PAID


def test_create_payment_can_be_forced_to_fail():
    provider = MockPaymentProvider(should_fail=lambda payment: True)
    result = provider.create_payment(_payment())
    assert result.success is False
    assert result.provider_payment_id == ""


def test_get_payment_status_reflects_current_status():
    provider = MockPaymentProvider()
    paid = _payment(status=PaymentStatus.PAID, provider_transaction_id="MOCK-abc")
    assert provider.get_payment_status(paid).success is True

    failed = _payment(status=PaymentStatus.FAILED)
    assert provider.get_payment_status(failed).success is False


def test_verify_payment_true_only_when_paid():
    provider = MockPaymentProvider()
    assert provider.verify_payment(_payment(status=PaymentStatus.PAID)) is True
    assert provider.verify_payment(_payment(status=PaymentStatus.PENDING)) is False


def test_refund_payment_succeeds():
    result = MockPaymentProvider().refund_payment(_payment(status=PaymentStatus.PAID), 100000)
    assert result.success is True
    assert "REFUND" in result.provider_payment_id

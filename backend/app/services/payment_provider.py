"""Payment provider abstraction (Phase 10 spec §7, §66). `PaymentProvider` is
the seam a real Click/Payme/Uzcard/Humo integration implements later —
`MockPaymentProvider` is the only implementation now (spec §70 DON'T DO: no
real provider this phase). Moved out of `payment_service.py` into its own
module per spec §54's file list.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from app.models.enums import PaymentStatus
from app.models.payment import Payment


@dataclass(frozen=True)
class ProviderResult:
    success: bool
    provider_payment_id: str
    status: PaymentStatus = PaymentStatus.PAID


class PaymentProvider(Protocol):
    def create_payment(
        self, payment: Payment, *, test_scenario: str | None = None
    ) -> ProviderResult: ...
    def get_payment_status(self, payment: Payment) -> ProviderResult: ...
    def verify_payment(self, payment: Payment) -> bool: ...
    def refund_payment(self, payment: Payment, amount: float) -> ProviderResult: ...


class MockPaymentProvider:
    """Synchronous, always-succeeds-unless-told-otherwise stand-in for a
    real gateway.

    Two independent ways to force a non-default outcome, kept separate on
    purpose:
    - `should_fail` (a Python callable) — for unit tests that want to
      inject failure without going through the HTTP layer (spec test
      scenario #3, unchanged since Phase 7).
    - `test_scenario` (a string carried on the payment request itself,
      `TEST_SUCCESS`/`TEST_FAILED`/`TEST_PENDING`, spec §66) — for exercising
      the same three outcomes end-to-end through the real API, since a
      buyer/QA engineer hitting `POST /buyer/orders/{id}/pay` has no way to
      pass a Python callable.
    """

    def __init__(self, should_fail: Callable[[Payment], bool] | None = None):
        self._should_fail = should_fail

    def create_payment(
        self, payment: Payment, *, test_scenario: str | None = None
    ) -> ProviderResult:
        if test_scenario == "TEST_FAILED":
            return ProviderResult(
                success=False, provider_payment_id="", status=PaymentStatus.FAILED
            )
        if test_scenario == "TEST_PENDING":
            return ProviderResult(
                success=True,
                provider_payment_id=f"MOCK-{uuid.uuid4().hex[:16]}",
                status=PaymentStatus.PROCESSING,
            )
        if self._should_fail is not None and self._should_fail(payment):
            return ProviderResult(
                success=False, provider_payment_id="", status=PaymentStatus.FAILED
            )
        return ProviderResult(success=True, provider_payment_id=f"MOCK-{uuid.uuid4().hex[:16]}")

    def get_payment_status(self, payment: Payment) -> ProviderResult:
        return ProviderResult(
            success=payment.status == PaymentStatus.PAID,
            provider_payment_id=payment.provider_transaction_id or "",
            status=payment.status,
        )

    def verify_payment(self, payment: Payment) -> bool:
        """Reconciliation hook (spec §48) — a real provider would look the
        payment up by `provider_payment_id` and confirm it matches; the mock
        has nothing external to check against, so it just confirms the
        payment reached a terminal PAID state."""
        return payment.status == PaymentStatus.PAID

    def refund_payment(self, payment: Payment, amount: float) -> ProviderResult:
        return ProviderResult(
            success=True, provider_payment_id=f"MOCK-REFUND-{uuid.uuid4().hex[:16]}"
        )

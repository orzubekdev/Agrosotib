"""Buckets `PaymentAttempt.error_code` (free text — MockPaymentProvider,
Phase 10) into the reporting-time taxonomy spec §48 wants. Retrofitting a
structured reason onto the provider itself is out of scope (no real payment
gateway exists yet to emit one); this is purely a best-effort classification
of the mock provider's own error codes, used only by analytics."""

from app.models.enums import PaymentFailureReason

_KEYWORD_MAP: dict[str, PaymentFailureReason] = {
    "INSUFFICIENT_FUNDS": PaymentFailureReason.INSUFFICIENT_FUNDS,
    "INSUFFICIENT": PaymentFailureReason.INSUFFICIENT_FUNDS,
    "BANK_ERROR": PaymentFailureReason.BANK_ERROR,
    "BANK": PaymentFailureReason.BANK_ERROR,
    "TIMEOUT": PaymentFailureReason.TIMEOUT,
    "CANCELLED": PaymentFailureReason.CANCELLED,
    "CANCELED": PaymentFailureReason.CANCELLED,
    "PROVIDER_DECLINED": PaymentFailureReason.PROVIDER_ERROR,
    "PROVIDER_ERROR": PaymentFailureReason.PROVIDER_ERROR,
    "DECLINED": PaymentFailureReason.PROVIDER_ERROR,
}


def classify_payment_failure(error_code: str | None) -> PaymentFailureReason:
    if not error_code:
        return PaymentFailureReason.UNKNOWN
    upper = error_code.upper()
    for keyword, reason in _KEYWORD_MAP.items():
        if keyword in upper:
            return reason
    return PaymentFailureReason.UNKNOWN

"""OTP delivery. `console` (default, dev-only) logs the code instead of
sending an SMS — swap OTP_PROVIDER=sms once a real gateway is wired up; the
rest of the auth flow doesn't change."""

import logging
from typing import Protocol

logger = logging.getLogger("agrosotib.otp")


class OtpProvider(Protocol):
    def send(self, phone: str, code: str) -> None: ...


class ConsoleOtpProvider:
    """Dev-only — prints/logs the code instead of sending a real SMS."""

    def send(self, phone: str, code: str) -> None:
        logger.info("OTP for %s: %s", phone, code)
        print(f"[DEV OTP] {phone}: {code}")  # noqa: T201 — the whole point of this provider


class SmsOtpProvider:
    """Placeholder for a real SMS gateway (Eskiz, Play Mobitel, etc.). Not
    implemented in Phase 3 per spec — MVP only needs console delivery."""

    def send(self, phone: str, code: str) -> None:
        raise NotImplementedError("OTP_PROVIDER=sms selected but no SMS gateway is configured yet")


def get_otp_provider(provider_name: str) -> OtpProvider:
    if provider_name == "sms":
        return SmsOtpProvider()
    return ConsoleOtpProvider()

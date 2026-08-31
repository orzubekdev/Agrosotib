"""OtpService against fakeredis — no real Redis server required."""

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    InvalidOtpError,
    OtpExpiredError,
    OtpRateLimitError,
    OtpTooManyAttemptsError,
)
from app.services.otp_service import OtpService, _otp_key


class RecordingOtpProvider:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def send(self, phone: str, code: str) -> None:
        self.sent.append((phone, code))


@pytest.fixture
def otp(fake_redis) -> OtpService:
    service = OtpService(fake_redis)
    service.provider = RecordingOtpProvider()
    return service


def _last_code(service: OtpService) -> str:
    return service.provider.sent[-1][1]


def test_send_generates_a_six_digit_numeric_code(otp: OtpService):
    otp.send("+998901234567")
    code = _last_code(otp)
    assert len(code) == 6
    assert code.isdigit()


def test_verify_succeeds_with_the_right_code(otp: OtpService):
    otp.send("+998901234567")
    otp.verify("+998901234567", _last_code(otp))  # no exception = success


def test_otp_is_one_time_use(otp: OtpService):
    otp.send("+998901234567")
    code = _last_code(otp)
    otp.verify("+998901234567", code)

    with pytest.raises(OtpExpiredError):
        otp.verify("+998901234567", code)


def test_verify_without_send_is_expired(otp: OtpService):
    with pytest.raises(OtpExpiredError):
        otp.verify("+998901234567", "123456")


def test_verify_wrong_code_is_invalid(otp: OtpService):
    otp.send("+998901234567")

    with pytest.raises(InvalidOtpError):
        otp.verify("+998901234567", "000000")

    # the real code still works afterwards — one wrong guess doesn't burn it
    otp.verify("+998901234567", _last_code(otp))


def test_too_many_wrong_attempts_locks_the_phone(otp: OtpService, fake_redis):
    settings = get_settings()
    otp.send("+998901234567")

    for _ in range(settings.otp_max_attempts - 1):
        with pytest.raises(InvalidOtpError):
            otp.verify("+998901234567", "000000")

    with pytest.raises(OtpTooManyAttemptsError):
        otp.verify("+998901234567", "000000")

    # locked out now — even the correct code (from a fresh send) is refused
    with pytest.raises(OtpTooManyAttemptsError):
        otp.send("+998901234567")


def test_otp_key_has_a_ttl_close_to_the_configured_expiry(otp: OtpService, fake_redis):
    settings = get_settings()
    otp.send("+998901234567")

    ttl = fake_redis.ttl(_otp_key("+998901234567"))
    assert 0 < ttl <= settings.otp_expire_seconds


def test_expired_otp_is_rejected(otp: OtpService, fake_redis):
    otp.send("+998901234567")
    code = _last_code(otp)

    fake_redis.delete(_otp_key("+998901234567"))  # simulate TTL expiry

    with pytest.raises(OtpExpiredError):
        otp.verify("+998901234567", code)


def test_send_is_rate_limited_per_minute(otp: OtpService):
    settings = get_settings()
    for _ in range(settings.otp_requests_per_minute):
        otp.send("+998907654321")

    with pytest.raises(OtpRateLimitError):
        otp.send("+998907654321")


def test_send_rate_limit_is_per_phone(otp: OtpService):
    settings = get_settings()
    for _ in range(settings.otp_requests_per_minute):
        otp.send("+998901111111")

    # a different phone is unaffected
    otp.send("+998902222222")

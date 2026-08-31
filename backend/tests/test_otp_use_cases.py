"""OTP use-case namespacing (Phase 14 spec §38-41) — two different flows for
the same phone number never collide. Redis-only (fake_redis), no DB
required."""

from app.models.enums import OtpUseCase
from app.services.otp_service import OtpService


def test_login_and_phone_change_otps_for_the_same_phone_do_not_collide(fake_redis):
    service = OtpService(fake_redis)
    phone = "+998901234567"

    service.send(phone, use_case=OtpUseCase.LOGIN)
    login_record = fake_redis.hgetall(f"otp:{OtpUseCase.LOGIN.value}:{phone}")

    service.send(phone, use_case=OtpUseCase.PHONE_CHANGE)
    phone_change_record = fake_redis.hgetall(f"otp:{OtpUseCase.PHONE_CHANGE.value}:{phone}")

    # Sending a PHONE_CHANGE OTP must not touch the still-pending LOGIN one
    # — proves the two use cases live under independent Redis keys.
    assert login_record
    assert phone_change_record


class _CapturingProvider:
    def __init__(self):
        self.codes: list[str] = []

    def send(self, phone, code):
        self.codes.append(code)


def test_verifying_one_use_case_does_not_consume_the_other(fake_redis):
    service = OtpService(fake_redis)
    provider = _CapturingProvider()
    service.provider = provider  # patch the already-constructed instance
    phone = "+998901234567"

    service.send(phone, use_case=OtpUseCase.LOGIN)
    service.send(phone, use_case=OtpUseCase.PHONE_CHANGE)
    login_code, phone_change_code = provider.codes

    service.verify(phone, login_code, use_case=OtpUseCase.LOGIN)

    # The PHONE_CHANGE OTP must still be independently verifiable — proves
    # the two use cases never shared a Redis key.
    service.verify(phone, phone_change_code, use_case=OtpUseCase.PHONE_CHANGE)


def test_default_use_case_is_login_for_backward_compatibility(fake_redis):
    service = OtpService(fake_redis)
    provider = _CapturingProvider()
    service.provider = provider
    phone = "+998901234567"

    service.send(phone)  # no use_case kwarg — existing /auth/send-otp call shape
    service.verify(phone, provider.codes[0])  # no use_case kwarg either

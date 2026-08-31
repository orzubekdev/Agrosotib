"""OTP generation, storage, and verification (Redis-backed). No database
access here — a phone number doesn't need to belong to an existing user to
receive an OTP.

Redis keys, namespaced by `OtpUseCase` (Phase 14 spec §38-41) so two
different flows for the same phone never collide (e.g. a LOGIN OTP mid-
flight doesn't block/consume a concurrent PHONE_CHANGE one):
    otp:{use_case}:{phone}          hash — {code_hash, attempts}, TTL = OTP_EXPIRE_SECONDS
    otp:blocked:{use_case}:{phone}  sentinel after too many attempts, TTL = OTP_LOCKOUT_SECONDS
    ratelimit:otp:...               fixed-window counters, see RateLimitService
"""

import hashlib
import logging
import secrets

import redis

from app.core.config import get_settings
from app.core.exceptions import (
    InvalidOtpError,
    OtpExpiredError,
    OtpRateLimitError,
    OtpTooManyAttemptsError,
)
from app.models.enums import OtpUseCase
from app.services.otp_providers import get_otp_provider
from app.services.rate_limit_service import RateLimitService

logger = logging.getLogger("agrosotib.auth")


def _otp_key(use_case: OtpUseCase, phone: str) -> str:
    return f"otp:{use_case.value}:{phone}"


def _blocked_key(use_case: OtpUseCase, phone: str) -> str:
    return f"otp:blocked:{use_case.value}:{phone}"


def _hash_code(phone: str, code: str) -> str:
    return hashlib.sha256(f"{phone}:{code}".encode()).hexdigest()


class OtpService:
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.settings = get_settings()
        self.rate_limiter = RateLimitService(redis_client)
        self.provider = get_otp_provider(self.settings.otp_provider)

    def _ensure_not_blocked(self, use_case: OtpUseCase, phone: str) -> None:
        if self.redis.exists(_blocked_key(use_case, phone)):
            raise OtpTooManyAttemptsError("Too many failed attempts — try again later")

    def send(
        self, phone: str, ip: str | None = None, *, use_case: OtpUseCase = OtpUseCase.LOGIN
    ) -> None:
        self._ensure_not_blocked(use_case, phone)

        if not self.rate_limiter.hit(
            f"ratelimit:otp:phone:{use_case.value}:{phone}:1m",
            limit=self.settings.otp_requests_per_minute,
            window_seconds=60,
        ):
            raise OtpRateLimitError("Too many OTP requests — wait a minute and try again")
        if not self.rate_limiter.hit(
            f"ratelimit:otp:phone:{use_case.value}:{phone}:1h",
            limit=self.settings.otp_requests_per_hour,
            window_seconds=3600,
        ):
            raise OtpRateLimitError("Too many OTP requests this hour — try again later")
        if ip:
            if not self.rate_limiter.hit(f"ratelimit:otp:ip:{ip}:1m", limit=10, window_seconds=60):
                raise OtpRateLimitError("Too many OTP requests from this network — wait a minute")

        code = f"{secrets.randbelow(1_000_000):06d}"
        key = _otp_key(use_case, phone)
        self.redis.hset(key, mapping={"code_hash": _hash_code(phone, code), "attempts": 0})
        self.redis.expire(key, self.settings.otp_expire_seconds)

        self.provider.send(phone, code)
        logger.info("OTP_REQUESTED phone=%s use_case=%s", phone, use_case.value)

    def verify(self, phone: str, code: str, *, use_case: OtpUseCase = OtpUseCase.LOGIN) -> None:
        """Raises OtpExpiredError / InvalidOtpError / OtpTooManyAttemptsError.
        Returns normally (and deletes the OTP — one-time use) on success."""
        self._ensure_not_blocked(use_case, phone)

        key = _otp_key(use_case, phone)
        record = self.redis.hgetall(key)
        if not record:
            raise OtpExpiredError("OTP is invalid or expired")

        if record.get("code_hash") == _hash_code(phone, code):
            self.redis.delete(key)
            logger.info("OTP_VERIFIED phone=%s use_case=%s", phone, use_case.value)
            return

        attempts = self.redis.hincrby(key, "attempts", 1)
        if attempts >= self.settings.otp_max_attempts:
            self.redis.delete(key)
            self.redis.set(_blocked_key(use_case, phone), "1", ex=self.settings.otp_lockout_seconds)
            logger.info("OTP_VERIFICATION_LOCKED phone=%s use_case=%s", phone, use_case.value)
            raise OtpTooManyAttemptsError("Too many failed attempts — try again later")

        raise InvalidOtpError("OTP is invalid or expired")

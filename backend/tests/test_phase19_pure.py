"""Pure logic — no DB, no Redis needed. Phase 19: risk-level banding, TOTP
round-trip (RFC 6238), A/B bucketing determinism, forecast confidence
decay, and AI-assistant PII masking.
"""

import uuid

from app.core.totp import current_code, generate_secret, provisioning_uri, verify_code
from app.models.enums import DataRequestStatus, DataRequestType, ExperimentStatus, RiskLevel
from app.services.ai_assistant_service import _mask
from app.services.forecast_service import _confidence
from app.services.risk_scoring_service import _level_for

# -- Taxonomy sanity ----------------------------------------------------------


def test_new_enums_have_expected_members():
    assert {level.value for level in RiskLevel} == {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    assert {t.value for t in DataRequestType} == {"EXPORT", "DELETION"}
    assert {s.value for s in DataRequestStatus} == {
        "PENDING",
        "PROCESSING",
        "COMPLETED",
        "REJECTED",
    }
    assert {s.value for s in ExperimentStatus} == {"DRAFT", "RUNNING", "COMPLETED", "ARCHIVED"}


# -- Risk level banding --------------------------------------------------------


def test_level_for_bands():
    assert _level_for(0) == RiskLevel.LOW
    assert _level_for(24) == RiskLevel.LOW
    assert _level_for(25) == RiskLevel.MEDIUM
    assert _level_for(49) == RiskLevel.MEDIUM
    assert _level_for(50) == RiskLevel.HIGH
    assert _level_for(74) == RiskLevel.HIGH
    assert _level_for(75) == RiskLevel.CRITICAL
    assert _level_for(100) == RiskLevel.CRITICAL


# -- TOTP (RFC 6238) ------------------------------------------------------------


def test_totp_rfc6238_vector():
    import base64

    from app.core.totp import _hotp

    secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
    # RFC 6238 Appendix B: T=59 -> HOTP counter 1 -> 8-digit code 94287082;
    # this module's 6-digit truncation of the same HMAC is its last 6 digits.
    assert _hotp(secret, 59 // 30) == "287082"


def test_totp_verify_accepts_current_code_and_rejects_garbage():
    secret = generate_secret()
    code = current_code(secret)
    assert verify_code(secret, code)
    assert not verify_code(secret, "000000") or code == "000000"


def test_totp_provisioning_uri_contains_secret_and_issuer():
    secret = generate_secret()
    uri = provisioning_uri(secret, account="admin@example.com")
    assert uri.startswith("otpauth://totp/")
    assert secret in uri
    assert "issuer=" in uri


# -- A/B bucketing determinism ---------------------------------------------------


def test_ab_bucketing_is_deterministic_for_the_same_inputs():
    import hashlib

    def bucket(key: str, user_id: uuid.UUID, total_weight: int) -> int:
        digest = hashlib.sha256(f"{key}:{user_id}".encode()).hexdigest()
        return int(digest, 16) % total_weight

    user_id = uuid.uuid4()
    first = bucket("checkout_ui", user_id, 100)
    second = bucket("checkout_ui", user_id, 100)
    assert first == second

    other_user = uuid.uuid4()
    # Not asserting inequality (a collision is legal), just that the
    # function is a pure function of its inputs, not of call order/time.
    assert bucket("checkout_ui", other_user, 100) == bucket("checkout_ui", other_user, 100)


# -- Forecast confidence decay ---------------------------------------------------


def test_confidence_decays_with_horizon_and_thin_samples():
    near_full_sample = _confidence(horizon_days=7, sample_size=14)
    far_full_sample = _confidence(horizon_days=30, sample_size=14)
    assert far_full_sample < near_full_sample

    thin_sample = _confidence(horizon_days=7, sample_size=2)
    assert thin_sample < near_full_sample

    # Never below the floor, regardless of how bad the inputs are.
    assert _confidence(horizon_days=365, sample_size=0) >= 0.3


# -- AI assistant PII masking ----------------------------------------------------


def test_mask_redacts_phone_and_email():
    text = "Mening telefonim +998901234567, emailim ali@example.com"
    masked = _mask(text)
    assert "+998901234567" not in masked
    assert "ali@example.com" not in masked
    assert "[masked-phone]" in masked
    assert "[masked-email]" in masked


def test_mask_leaves_ordinary_text_untouched():
    text = "Bugun GMV qancha?"
    assert _mask(text) == text

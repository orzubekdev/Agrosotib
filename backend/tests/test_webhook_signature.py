"""Pure logic — no DB needed. Webhook signature/timestamp verification
(Phase 10 spec §12, tests #6-7 webhook signature/idempotency)."""

import hashlib
import hmac
import time

from app.api.v1.webhooks import _verify_signature
from app.core.config import get_settings


def _sign(body: bytes) -> str:
    secret = get_settings().payment_webhook_secret
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature_and_fresh_timestamp_passes():
    body = b'{"event_id": "evt_1"}'
    now = int(time.time())
    assert _verify_signature(body, _sign(body), now) is True


def test_missing_signature_fails():
    body = b'{"event_id": "evt_1"}'
    assert _verify_signature(body, None, int(time.time())) is False


def test_tampered_body_fails_signature():
    body = b'{"event_id": "evt_1"}'
    tampered = b'{"event_id": "evt_2"}'
    assert _verify_signature(tampered, _sign(body), int(time.time())) is False


def test_stale_timestamp_fails_even_with_valid_signature():
    body = b'{"event_id": "evt_1"}'
    old_timestamp = int(time.time()) - get_settings().webhook_timestamp_tolerance_seconds - 60
    assert _verify_signature(body, _sign(body), old_timestamp) is False


def test_wrong_secret_fails():
    body = b'{"event_id": "evt_1"}'
    wrong_signature = hmac.new(b"wrong-secret", body, hashlib.sha256).hexdigest()
    assert _verify_signature(body, wrong_signature, int(time.time())) is False

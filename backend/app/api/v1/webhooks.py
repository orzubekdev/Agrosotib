"""Payment provider webhooks (Phase 10 spec §11-13). `POST /payments/
webhook/{provider}` — signature-verified, timestamp-bounded,
`(provider, event_id)`-deduplicated. No real provider is wired up this
phase (spec §70 DON'T DO) — `MOCK` is the only accepted `{provider}` value,
but the endpoint's own contract (signature/timestamp/event_id checks) is
provider-agnostic, so plugging in a real one later only means adding its
name and secret, not touching this route.
"""

import hashlib
import hmac
import time

import redis
from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import (
    DuplicateWebhookEventError,
    InvalidWebhookSignatureError,
    UnknownPaymentProviderError,
    WebhookRateLimitError,
)
from app.core.redis import get_redis
from app.core.request_utils import client_ip
from app.models.enums import PaymentProviderName
from app.schemas.webhook import WebhookAck
from app.services.payment_service import PaymentService
from app.services.rate_limit_service import RateLimitService

router = APIRouter(prefix="/payments/webhook", tags=["webhooks"])


class WebhookPayload(BaseModel):
    event_id: str
    event_type: str
    provider_payment_id: str | None = None
    timestamp: int
    data: dict = {}


def _verify_signature(raw_body: bytes, signature: str | None, timestamp: int) -> bool:
    settings = get_settings()
    if not signature:
        return False
    if abs(time.time() - timestamp) > settings.webhook_timestamp_tolerance_seconds:
        return False
    expected = hmac.new(
        settings.payment_webhook_secret.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post(
    "/{provider}",
    response_model=WebhookAck,
    summary="Payment provider webhook (signature-verified, idempotent)",
    responses={
        401: {"description": "INVALID_WEBHOOK_SIGNATURE"},
        404: {"description": "UNKNOWN_PAYMENT_PROVIDER"},
    },
)
async def payment_webhook(
    provider: str,
    request: Request,
    x_signature: str | None = Header(None, alias="X-Signature"),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> WebhookAck:
    # Phase 20 spec §50 — defense-in-depth against flooding; the real gate
    # is the signature check below (an invalid signature is rejected no
    # matter the volume), so this is IP-keyed rather than per-event, purely
    # to cap how much CPU a hostile/misbehaving sender can burn here.
    settings = get_settings()
    ip = client_ip(request) or "unknown"
    if not RateLimitService(redis_client).hit(
        f"ratelimit:webhook:ip:{ip}",
        limit=settings.webhook_rate_limit_per_minute,
        window_seconds=60,
    ):
        raise WebhookRateLimitError("Too many webhook requests from this source")

    try:
        provider_name = PaymentProviderName(provider.upper())
    except ValueError as exc:
        raise UnknownPaymentProviderError(f"Unknown payment provider: {provider}") from exc
    if provider_name != PaymentProviderName.MOCK:
        raise UnknownPaymentProviderError(f"Provider not integrated yet: {provider}")

    raw_body = await request.body()
    payload = WebhookPayload.model_validate_json(raw_body)
    signature_valid = _verify_signature(raw_body, x_signature, payload.timestamp)
    if not signature_valid:
        raise InvalidWebhookSignatureError("Webhook signature verification failed")

    try:
        PaymentService(db).handle_webhook(
            provider=provider_name,
            event_id=payload.event_id,
            event_type=payload.event_type,
            provider_payment_id=payload.provider_payment_id,
            payload=payload.model_dump(mode="json"),
            signature_valid=signature_valid,
        )
    except DuplicateWebhookEventError:
        # Already processed — providers retry on anything but a 2xx, so
        # this must still ack successfully (spec §13).
        pass
    return WebhookAck()

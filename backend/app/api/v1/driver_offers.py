"""Driver job offers — list/accept/reject (Phase 8 spec §19-26, Phase 13
spec §12, §16, §82-83)."""

import uuid
from datetime import timedelta

import redis
from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_driver_profile
from app.core.exceptions import DriverOfferRateLimitError
from app.core.redis import get_redis
from app.models.delivery import DriverOffer
from app.models.driver import DriverProfile
from app.models.enums import DriverOfferStatus
from app.schemas.delivery import (
    DriverOfferJobCard,
    DriverOfferRead,
    OfferRejectRequest,
    OrderSummaryForDriver,
    PointRead,
)
from app.schemas.pagination import Page
from app.services.driver_offer_service import DriverOfferService
from app.services.rate_limit_service import RateLimitService

router = APIRouter(prefix="/driver/offers", tags=["driver-offers"])


def get_offer_service(db: Session = Depends(get_db)) -> DriverOfferService:
    return DriverOfferService(db)


def _enforce_rate_limit(
    redis_client: redis.Redis, driver_id: uuid.UUID, *, action: str, limit: int
) -> None:
    if not RateLimitService(redis_client).hit(
        f"driver_offer_{action}_rl:{driver_id}", limit=limit, window_seconds=60
    ):
        raise DriverOfferRateLimitError(f"Too many {action} attempts — try again shortly")


def _to_job_card(offer: DriverOffer, *, timeout_seconds: int) -> DriverOfferJobCard:
    delivery_request = offer.delivery_request
    order = delivery_request.order
    pickup = order.pickup_address
    destination = order.delivery_address

    return DriverOfferJobCard(
        offer=DriverOfferRead.model_validate(offer),
        order=OrderSummaryForDriver(
            order_number=order.order_number,
            pickup_address_line=pickup.address_line if pickup else "",
            delivery_address_line=destination.address_line if destination else None,
            buyer_note=order.buyer_note,
        ),
        pickup=PointRead(
            latitude=float(pickup.latitude) if pickup else 0.0,
            longitude=float(pickup.longitude) if pickup else 0.0,
        ),
        destination=PointRead(
            latitude=float(destination.latitude) if destination else 0.0,
            longitude=float(destination.longitude) if destination else 0.0,
        ),
        distance_km=offer.distance_to_pickup_km,
        cargo_weight_kg=float(delivery_request.cargo_weight_kg),
        vehicle_type_required=delivery_request.vehicle_type_required,
        expires_at=offer.sent_at + timedelta(seconds=timeout_seconds),
    )


@router.get("", response_model=Page[DriverOfferJobCard], summary="List my offers")
def list_offers(
    status: DriverOfferStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverOfferService = Depends(get_offer_service),
) -> Page[DriverOfferJobCard]:
    timeout = get_settings().driver_offer_timeout_seconds
    result = service.list_for_driver(driver, status=status, page=page, page_size=page_size)
    return Page.of(
        [_to_job_card(o, timeout_seconds=timeout) for o in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post(
    "/{offer_id}/accept",
    response_model=DriverOfferRead,
    summary="Accept a job offer",
    description="Supports an `Idempotency-Key` header (spec §82) — a retried accept with the "
    "same key returns the assignment the first successful call already created.",
    responses={
        400: {
            "description": "OFFER_NOT_RESPONDABLE, NO_ACTIVE_VEHICLE, or VEHICLE_CAPACITY_EXCEEDED"
        },
        404: {"description": "OFFER_NOT_FOUND"},
        409: {"description": "DELIVERY_ALREADY_ASSIGNED"},
        429: {"description": "DRIVER_OFFER_RATE_LIMIT"},
    },
)
def accept_offer(
    offer_id: uuid.UUID,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverOfferService = Depends(get_offer_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> DriverOfferRead:
    settings = get_settings()
    _enforce_rate_limit(
        redis_client,
        driver.id,
        action="accept",
        limit=settings.driver_offer_accept_rate_limit_per_minute,
    )
    service.accept(driver, offer_id, idempotency_key=idempotency_key)
    # OFFER_CANCELLED realtime pushes to the other offered drivers are
    # emitted inside DriverOfferService.accept() itself (spec §42) — no
    # extra step needed here now that WebSocket delivery is buffered on the
    # session and flushed after commit (app/core/realtime_hooks.py).
    return DriverOfferRead.model_validate(service.get(driver, offer_id))


@router.post(
    "/{offer_id}/reject",
    response_model=DriverOfferRead,
    summary="Reject a job offer",
    responses={
        400: {"description": "OFFER_NOT_RESPONDABLE"},
        404: {"description": "OFFER_NOT_FOUND"},
        429: {"description": "DRIVER_OFFER_RATE_LIMIT"},
    },
)
def reject_offer(
    offer_id: uuid.UUID,
    payload: OfferRejectRequest,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: DriverOfferService = Depends(get_offer_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> DriverOfferRead:
    settings = get_settings()
    _enforce_rate_limit(
        redis_client,
        driver.id,
        action="reject",
        limit=settings.driver_offer_reject_rate_limit_per_minute,
    )
    return DriverOfferRead.model_validate(service.reject(driver, offer_id, payload))

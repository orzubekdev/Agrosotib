"""Farmer/driver payout requests + admin processing (Phase 10 spec §37-41,
§52)."""

import uuid
from datetime import date
from decimal import Decimal

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import (
    get_current_driver_profile,
    require_approved_seller,
    require_driver_logistics_enabled,
    require_permission,
)
from app.core.exceptions import PayoutRateLimitError
from app.core.redis import get_redis
from app.models.driver import DriverProfile
from app.models.enums import PayoutStatus, WalletOwnerType
from app.models.farmer import SellerProfile
from app.models.user import User
from app.repositories.payout_repository import PayoutRepository
from app.schemas.pagination import Page
from app.schemas.payout import PayoutFailRequest, PayoutRead, PayoutRequestCreate
from app.services.payout_service import PayoutService
from app.services.rate_limit_service import RateLimitService

router = APIRouter(tags=["payouts"])
admin_router = APIRouter(prefix="/admin/payouts", tags=["admin"])

_require_manage = require_permission("payouts.manage")


def get_payout_service(db: Session = Depends(get_db)) -> PayoutService:
    return PayoutService(db)


def _check_rate_limit(redis_client: redis.Redis, key: str) -> None:
    settings = get_settings()
    if not RateLimitService(redis_client).hit(
        f"payout_rl:{key}", limit=settings.payout_rate_limit_per_minute, window_seconds=60
    ):
        raise PayoutRateLimitError("Too many payout requests — try again shortly")


@router.post(
    "/farmer/payouts",
    response_model=PayoutRead,
    status_code=201,
    summary="Request a payout from my available balance",
    responses={
        400: {"description": "INVALID_PAYOUT_AMOUNT/PAYOUT_AMOUNT_TOO_LOW/INSUFFICIENT_BALANCE"},
        429: {"description": "PAYOUT_RATE_LIMIT"},
    },
)
def request_farmer_payout(
    payload: PayoutRequestCreate,
    farmer: SellerProfile = Depends(require_approved_seller),
    service: PayoutService = Depends(get_payout_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> PayoutRead:
    _check_rate_limit(redis_client, str(farmer.id))
    payout = service.request(
        WalletOwnerType.FARMER,
        farmer.id,
        user_id=farmer.user_id,
        amount=Decimal(str(payload.amount)),
        destination=payload.destination,
    )
    return PayoutRead.model_validate(payout)


@router.get("/farmer/payouts", response_model=Page[PayoutRead], summary="My payout history")
def list_farmer_payouts(
    status: PayoutStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    farmer: SellerProfile = Depends(require_approved_seller),
    db: Session = Depends(get_db),
) -> Page[PayoutRead]:
    items, total = PayoutRepository(db).list_for_owner_paginated(
        WalletOwnerType.FARMER,
        farmer.id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [PayoutRead.model_validate(p) for p in items], page=page, page_size=page_size, total=total
    )


@router.post(
    "/driver/payouts",
    response_model=PayoutRead,
    status_code=201,
    summary="Request a payout from my available balance",
    responses={
        400: {"description": "INVALID_PAYOUT_AMOUNT/PAYOUT_AMOUNT_TOO_LOW/INSUFFICIENT_BALANCE"},
        404: {"description": "DRIVER_LOGISTICS_DISABLED"},
        429: {"description": "PAYOUT_RATE_LIMIT"},
    },
    dependencies=[Depends(require_driver_logistics_enabled)],
)
def request_driver_payout(
    payload: PayoutRequestCreate,
    driver: DriverProfile = Depends(get_current_driver_profile),
    service: PayoutService = Depends(get_payout_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> PayoutRead:
    _check_rate_limit(redis_client, str(driver.id))
    payout = service.request(
        WalletOwnerType.DRIVER,
        driver.id,
        user_id=driver.user_id,
        amount=Decimal(str(payload.amount)),
        destination=payload.destination,
    )
    return PayoutRead.model_validate(payout)


@router.get(
    "/driver/payouts",
    response_model=Page[PayoutRead],
    summary="My payout history",
    dependencies=[Depends(require_driver_logistics_enabled)],
)
def list_driver_payouts(
    status: PayoutStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    driver: DriverProfile = Depends(get_current_driver_profile),
    db: Session = Depends(get_db),
) -> Page[PayoutRead]:
    items, total = PayoutRepository(db).list_for_owner_paginated(
        WalletOwnerType.DRIVER,
        driver.id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [PayoutRead.model_validate(p) for p in items], page=page, page_size=page_size, total=total
    )


@admin_router.get("", response_model=Page[PayoutRead], summary="All payouts")
def admin_list_payouts(
    owner_type: WalletOwnerType | None = None,
    status: PayoutStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> Page[PayoutRead]:
    items, total = PayoutRepository(db).list_paginated(
        owner_type=owner_type,
        status=status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [PayoutRead.model_validate(p) for p in items], page=page, page_size=page_size, total=total
    )


def _resolve_owner_user_id(db: Session, payout) -> uuid.UUID:
    if payout.owner_type == WalletOwnerType.FARMER:
        from app.models.farmer import SellerProfile as _Farmer

        owner = db.get(_Farmer, payout.owner_id)
    else:
        from app.models.driver import DriverProfile as _Driver

        owner = db.get(_Driver, payout.owner_id)
    return owner.user_id


@admin_router.post(
    "/{payout_id}/complete",
    response_model=PayoutRead,
    summary="Mark a payout completed",
    responses={404: {"description": "PAYOUT_NOT_FOUND"}},
)
def admin_complete_payout(
    payout_id: uuid.UUID,
    user: User = Depends(_require_manage),
    service: PayoutService = Depends(get_payout_service),
    db: Session = Depends(get_db),
) -> PayoutRead:
    payout = PayoutRepository(db).get(payout_id)
    owner_user_id = _resolve_owner_user_id(db, payout) if payout else user.id
    return PayoutRead.model_validate(
        service.admin_complete(user.id, payout_id, user_id=owner_user_id)
    )


@admin_router.post(
    "/{payout_id}/fail",
    response_model=PayoutRead,
    summary="Mark a payout failed (refunds the debited amount back to the wallet)",
    responses={404: {"description": "PAYOUT_NOT_FOUND"}},
)
def admin_fail_payout(
    payout_id: uuid.UUID,
    payload: PayoutFailRequest,
    user: User = Depends(_require_manage),
    service: PayoutService = Depends(get_payout_service),
    db: Session = Depends(get_db),
) -> PayoutRead:
    payout = PayoutRepository(db).get(payout_id)
    owner_user_id = _resolve_owner_user_id(db, payout) if payout else user.id
    return PayoutRead.model_validate(
        service.admin_fail(user.id, payout_id, user_id=owner_user_id, reason=payload.reason)
    )


@admin_router.post(
    "/{payout_id}/retry",
    response_model=PayoutRead,
    summary="Retry a FAILED payout (re-debits the wallet, up to payout_max_retries)",
    responses={
        404: {"description": "PAYOUT_NOT_FOUND"},
        409: {"description": "PAYOUT_NOT_RETRYABLE or PAYOUT_RETRY_LIMIT_EXCEEDED"},
    },
)
def admin_retry_payout(
    payout_id: uuid.UUID,
    user: User = Depends(_require_manage),
    service: PayoutService = Depends(get_payout_service),
    db: Session = Depends(get_db),
) -> PayoutRead:
    payout = PayoutRepository(db).get(payout_id)
    owner_user_id = _resolve_owner_user_id(db, payout) if payout else user.id
    return PayoutRead.model_validate(service.admin_retry(user.id, payout_id, user_id=owner_user_id))

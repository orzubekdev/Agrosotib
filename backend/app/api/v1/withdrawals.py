"""`POST/GET /withdrawals` (Phase 18 spec §101-108's literal naming) — a
thin, role-agnostic wrapper over the same `PayoutService`/`Payout` model
already built and tested in Phase 10 (`payouts.py`'s `/farmer/payouts` and
`/driver/payouts`, kept as-is — see `app/models/payout.py`'s docstring for
why "Payout" wasn't renamed to "Withdrawal"). This router just resolves
"withdrawal" to whichever profile (farmer or driver) the authenticated user
actually has, so callers using the spec's exact path get the same behavior.
"""

import uuid
from decimal import Decimal

import redis
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.payouts import _check_rate_limit
from app.core.database import get_db
from app.core.dependencies import get_current_active_user
from app.core.exceptions import ForbiddenError, PayoutNotFoundError
from app.core.redis import get_redis
from app.models.enums import WalletOwnerType
from app.models.user import User
from app.repositories.payout_repository import PayoutRepository
from app.schemas.pagination import Page
from app.schemas.payout import PayoutRead, PayoutRequestCreate
from app.services.payout_service import PayoutService

router = APIRouter(prefix="/withdrawals", tags=["payouts"])


def get_payout_service(db: Session = Depends(get_db)) -> PayoutService:
    return PayoutService(db)


def _resolve_owner(user: User) -> tuple[WalletOwnerType, uuid.UUID]:
    if user.farmer_profile is not None:
        return WalletOwnerType.FARMER, user.farmer_profile.id
    if user.driver_profile is not None:
        return WalletOwnerType.DRIVER, user.driver_profile.id
    raise ForbiddenError("Only farmers and drivers can request withdrawals")


@router.post(
    "",
    response_model=PayoutRead,
    status_code=201,
    summary="Request a withdrawal from my available balance",
    responses={
        400: {"description": "INVALID_PAYOUT_AMOUNT/PAYOUT_AMOUNT_TOO_LOW/PAYOUT_AMOUNT_TOO_HIGH"},
        403: {"description": "FORBIDDEN"},
        429: {"description": "PAYOUT_RATE_LIMIT"},
    },
)
def request_withdrawal(
    payload: PayoutRequestCreate,
    user: User = Depends(get_current_active_user),
    service: PayoutService = Depends(get_payout_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> PayoutRead:
    owner_type, owner_id = _resolve_owner(user)
    _check_rate_limit(redis_client, str(owner_id))
    payout = service.request(
        owner_type,
        owner_id,
        user_id=user.id,
        amount=Decimal(str(payload.amount)),
        destination=payload.destination,
    )
    return PayoutRead.model_validate(payout)


@router.get("", response_model=Page[PayoutRead], summary="My withdrawal history")
def list_my_withdrawals(
    page: int = 1,
    page_size: int = 20,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Page[PayoutRead]:
    owner_type, owner_id = _resolve_owner(user)
    items, total = PayoutRepository(db).list_for_owner_paginated(
        owner_type,
        owner_id,
        status=None,
        date_from=None,
        date_to=None,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [PayoutRead.model_validate(p) for p in items], page=page, page_size=page_size, total=total
    )


@router.get("/{withdrawal_id}", response_model=PayoutRead, summary="My withdrawal detail")
def get_my_withdrawal(
    withdrawal_id: uuid.UUID,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PayoutRead:
    owner_type, owner_id = _resolve_owner(user)
    payout = PayoutRepository(db).get(withdrawal_id)
    if payout is None or payout.owner_type != owner_type or payout.owner_id != owner_id:
        raise PayoutNotFoundError("Withdrawal not found")
    return PayoutRead.model_validate(payout)

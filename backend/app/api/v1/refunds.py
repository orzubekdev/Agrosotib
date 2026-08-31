"""Buyer refund requests + admin review (Phase 10 spec §32-36, §52)."""

import uuid
from decimal import Decimal

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import require_active_buyer, require_permission
from app.core.exceptions import RefundRateLimitError
from app.core.redis import get_redis
from app.models.buyer import BuyerProfile
from app.models.enums import RefundStatus
from app.models.user import User
from app.repositories.refund_repository import RefundRepository
from app.schemas.pagination import Page
from app.schemas.refund import RefundRead, RefundRejectRequest, RefundRequestCreate
from app.services.order_service import OrderService
from app.services.rate_limit_service import RateLimitService
from app.services.refund_service import RefundService

router = APIRouter(prefix="/buyer/orders", tags=["refunds"])
# Deliberately a *separate* prefix from `router` above (not nested under
# `/buyer/orders/{order_id}/...`) — a bare `/buyer/orders/refunds` would
# collide with `GET /buyer/orders/{order_id}` (buyer_orders.py) at route-
# matching time: FastAPI resolves the path segment against that dynamic
# route first, and "refunds" failing UUID validation there returns a 422
# instead of falling through to try this router's static route.
my_refunds_router = APIRouter(prefix="/buyer/refunds", tags=["refunds"])
admin_router = APIRouter(prefix="/admin/refunds", tags=["admin"])

_require_manage = require_permission("refunds.manage")


def get_refund_service(db: Session = Depends(get_db)) -> RefundService:
    return RefundService(db)


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


@router.post(
    "/{order_id}/refund-request",
    response_model=RefundRead,
    status_code=201,
    summary="Request a refund for a paid order",
    responses={
        400: {"description": "INVALID_REFUND_AMOUNT or REFUND_AMOUNT_EXCEEDS_PAID"},
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_NOT_FOUND or PAYMENT_NOT_FOUND"},
        429: {"description": "REFUND_RATE_LIMIT"},
    },
)
def request_refund(
    order_id: uuid.UUID,
    payload: RefundRequestCreate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    order_service: OrderService = Depends(get_order_service),
    refund_service: RefundService = Depends(get_refund_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> RefundRead:
    settings = get_settings()
    if not RateLimitService(redis_client).hit(
        f"refund_rl:{buyer.id}", limit=settings.refund_rate_limit_per_minute, window_seconds=60
    ):
        raise RefundRateLimitError("Too many refund requests — try again shortly")

    order = order_service.get_owned_buyer_order(buyer, order_id)
    refund = refund_service.request_refund(
        buyer,
        order,
        reason=payload.reason,
        amount=(None if payload.amount is None else Decimal(str(payload.amount))),
        order_item_id=payload.order_item_id,
        note=payload.note,
    )
    return RefundRead.model_validate(refund)


@my_refunds_router.get(
    "",
    response_model=Page[RefundRead],
    summary="My refund requests",
)
def list_my_refunds(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_active_buyer),
    db: Session = Depends(get_db),
) -> Page[RefundRead]:
    items, total = RefundRepository(db).list_for_buyer_paginated(
        buyer.id, page=page, page_size=page_size
    )
    return Page.of(
        [RefundRead.model_validate(r) for r in items], page=page, page_size=page_size, total=total
    )


@admin_router.get("", response_model=Page[RefundRead], summary="All refunds")
def admin_list_refunds(
    status: RefundStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> Page[RefundRead]:
    items, total = RefundRepository(db).list_paginated(
        status=status, page=page, page_size=page_size
    )
    return Page.of(
        [RefundRead.model_validate(r) for r in items], page=page, page_size=page_size, total=total
    )


@admin_router.post(
    "/{refund_id}/approve",
    response_model=RefundRead,
    summary="Approve a refund request (triggers provider refund immediately)",
    responses={
        400: {"description": "REFUND_NOT_APPROVABLE"},
        404: {"description": "REFUND_NOT_FOUND"},
    },
)
def admin_approve_refund(
    refund_id: uuid.UUID,
    user: User = Depends(_require_manage),
    refund_service: RefundService = Depends(get_refund_service),
) -> RefundRead:
    return RefundRead.model_validate(refund_service.admin_approve(user.id, refund_id))


@admin_router.post(
    "/{refund_id}/reject",
    response_model=RefundRead,
    summary="Reject a refund request",
    responses={
        400: {"description": "REFUND_NOT_APPROVABLE"},
        404: {"description": "REFUND_NOT_FOUND"},
    },
)
def admin_reject_refund(
    refund_id: uuid.UUID,
    payload: RefundRejectRequest,
    user: User = Depends(_require_manage),
    refund_service: RefundService = Depends(get_refund_service),
) -> RefundRead:
    return RefundRead.model_validate(refund_service.admin_reject(user.id, refund_id, payload.note))

"""Buyer payment disputes + admin review (Phase 18 spec §57-61)."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer, require_permission
from app.models.buyer import BuyerProfile
from app.models.enums import DisputeStatus
from app.models.user import User
from app.repositories.dispute_repository import DisputeRepository
from app.schemas.dispute import DisputeCreate, DisputeRead, DisputeResolveRequest
from app.schemas.pagination import Page
from app.services.dispute_service import DisputeService
from app.services.order_service import OrderService

router = APIRouter(prefix="/buyer/orders", tags=["disputes"])
# Same route-collision reasoning as refunds.py's my_refunds_router — kept as
# a separate top-level prefix so "disputes" never gets tried as a UUID path
# param against `GET /buyer/orders/{order_id}`.
my_disputes_router = APIRouter(prefix="/buyer/disputes", tags=["disputes"])
admin_router = APIRouter(prefix="/admin/disputes", tags=["admin"])

_require_manage = require_permission("disputes.manage")


def get_dispute_service(db: Session = Depends(get_db)) -> DisputeService:
    return DisputeService(db)


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


@router.post(
    "/{order_id}/disputes",
    response_model=DisputeRead,
    status_code=201,
    summary="Open a dispute on a paid order",
    responses={
        403: {"description": "FORBIDDEN or BUYER_SUSPENDED"},
        404: {"description": "ORDER_NOT_FOUND"},
        409: {"description": "DISPUTE_ALREADY_OPEN"},
    },
)
def open_dispute(
    order_id: uuid.UUID,
    payload: DisputeCreate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    order_service: OrderService = Depends(get_order_service),
    dispute_service: DisputeService = Depends(get_dispute_service),
) -> DisputeRead:
    order = order_service.get_owned_buyer_order(buyer, order_id)
    dispute = dispute_service.open(
        order,
        opened_by_user_id=buyer.user_id,
        reason=payload.reason,
        description=payload.description,
    )
    return DisputeRead.model_validate(dispute)


@my_disputes_router.get("", response_model=Page[DisputeRead], summary="My disputes")
def list_my_disputes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_active_buyer),
    db: Session = Depends(get_db),
) -> Page[DisputeRead]:
    items, total = DisputeRepository(db).list_for_buyer_paginated(
        buyer.user_id, page=page, page_size=page_size
    )
    return Page.of(
        [DisputeRead.model_validate(d) for d in items], page=page, page_size=page_size, total=total
    )


@my_disputes_router.get("/{dispute_id}", response_model=DisputeRead, summary="My dispute detail")
def get_my_dispute(
    dispute_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    dispute_service: DisputeService = Depends(get_dispute_service),
) -> DisputeRead:
    return DisputeRead.model_validate(dispute_service.get_owned(buyer.user_id, dispute_id))


@admin_router.get("", response_model=Page[DisputeRead], summary="All disputes")
def admin_list_disputes(
    status: DisputeStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> Page[DisputeRead]:
    items, total = DisputeRepository(db).list_admin_paginated(
        status=status, page=page, page_size=page_size
    )
    return Page.of(
        [DisputeRead.model_validate(d) for d in items], page=page, page_size=page_size, total=total
    )


@admin_router.post(
    "/{dispute_id}/resolve",
    response_model=DisputeRead,
    summary="Resolve a dispute (full/partial refund, release funds, or reject)",
    responses={
        400: {"description": "INVALID_REFUND_AMOUNT or REFUND_AMOUNT_EXCEEDS_PAID"},
        404: {"description": "DISPUTE_NOT_FOUND"},
        409: {"description": "DISPUTE_ALREADY_RESOLVED or ESCROW_NOT_RELEASABLE"},
        502: {"description": "DISPUTE_REFUND_FAILED"},
    },
)
def admin_resolve_dispute(
    dispute_id: uuid.UUID,
    payload: DisputeResolveRequest,
    user: User = Depends(_require_manage),
    dispute_service: DisputeService = Depends(get_dispute_service),
) -> DisputeRead:
    dispute = dispute_service.admin_resolve(
        user.id,
        dispute_id,
        action=payload.action,
        note=payload.note,
        amount=(None if payload.amount is None else Decimal(str(payload.amount))),
    )
    return DisputeRead.model_validate(dispute)

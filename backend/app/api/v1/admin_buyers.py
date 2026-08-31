"""Admin buyer management — list/detail/status. Status changes are audited
to `admin_actions` (app/services/buyer_service.py)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.buyer import BuyerProfile
from app.models.enums import BusinessType, BuyerStatus
from app.models.user import User
from app.schemas.buyer import (
    AdminBuyerRead,
    BuyerListFilters,
    BuyerStatusUpdate,
    BuyerVerificationUpdate,
)
from app.schemas.pagination import Page
from app.services.buyer_service import BuyerService

router = APIRouter(prefix="/admin/buyers", tags=["admin"])

_require_read = require_permission("users.read")
_require_block = require_permission("users.block")
_require_verify = require_permission("buyers.verify")


def get_buyer_service(db: Session = Depends(get_db)) -> BuyerService:
    return BuyerService(db)


def _to_admin_read(buyer: BuyerProfile) -> AdminBuyerRead:
    return AdminBuyerRead(
        id=buyer.id,
        user_id=buyer.user_id,
        company_name=buyer.company_name,
        business_type=buyer.business_type,
        tax_id=buyer.tax_id,
        description=buyer.description,
        phone=buyer.user.phone,
        full_name=buyer.user.full_name,
        rating=float(buyer.rating),
        status=buyer.status,
        verification_status=buyer.verification_status,
        created_at=buyer.created_at,
        updated_at=buyer.updated_at,
    )


@router.get(
    "",
    response_model=Page[AdminBuyerRead],
    summary="List buyers",
    description="Filter by business_type/status/min_rating/date range; search company_name/phone.",
)
def list_buyers(
    business_type: BusinessType | None = None,
    status: BuyerStatus | None = None,
    min_rating: float | None = Query(None, ge=0, le=5),
    created_after: date | None = None,
    created_before: date | None = None,
    search: str | None = Query(None, max_length=255),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: BuyerService = Depends(get_buyer_service),
) -> Page[AdminBuyerRead]:
    filters = BuyerListFilters(
        business_type=business_type,
        status=status,
        min_rating=min_rating,
        created_after=created_after,
        created_before=created_before,
        search=search,
    )
    items, total = service.admin_list(filters, page=page, page_size=page_size)
    return Page.of([_to_admin_read(b) for b in items], page=page, page_size=page_size, total=total)


@router.get(
    "/{buyer_id}",
    response_model=AdminBuyerRead,
    summary="Buyer details",
    responses={404: {"description": "BUYER_NOT_FOUND"}},
)
def get_buyer(
    buyer_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: BuyerService = Depends(get_buyer_service),
) -> AdminBuyerRead:
    return _to_admin_read(service.admin_get(buyer_id))


@router.patch(
    "/{buyer_id}/status",
    response_model=AdminBuyerRead,
    summary="Suspend or unsuspend a buyer",
    description='Body: {"status": "ACTIVE"|"SUSPENDED", "note": "..."}. Logged to admin_actions.',
    responses={404: {"description": "BUYER_NOT_FOUND"}},
)
def set_status(
    buyer_id: uuid.UUID,
    payload: BuyerStatusUpdate,
    admin: User = Depends(_require_block),
    service: BuyerService = Depends(get_buyer_service),
) -> AdminBuyerRead:
    return _to_admin_read(service.admin_set_status(admin, buyer_id, payload))


@router.patch(
    "/{buyer_id}/verification",
    response_model=AdminBuyerRead,
    summary="Approve/reject a buyer's business verification (Phase 19 spec §13-14)",
    description='Body: {"status": "PENDING"|"APPROVED"|"REJECTED", "note": "..."}.',
    responses={404: {"description": "BUYER_NOT_FOUND"}},
)
def set_verification(
    buyer_id: uuid.UUID,
    payload: BuyerVerificationUpdate,
    admin: User = Depends(_require_verify),
    service: BuyerService = Depends(get_buyer_service),
) -> AdminBuyerRead:
    return _to_admin_read(service.admin_set_verification(admin, buyer_id, payload))

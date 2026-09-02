"""Admin farmer management — list/detail/verify/suspend. Every mutation is
audited to `admin_actions` (app/services/farmer_service.py)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.enums import DocumentStatus, FarmerStatus, VerificationStatus
from app.models.farmer import SellerProfile
from app.models.user import User
from app.schemas.farmer import (
    AdminSellerRead,
    SellerAccountStatusUpdate,
    SellerListFilters,
    SellerVerificationUpdate,
)
from app.schemas.farmer_document import FarmerDocumentRead
from app.schemas.pagination import Page
from app.services.farmer_document_service import FarmerDocumentService
from app.services.farmer_service import SellerService

router = APIRouter(prefix="/admin/farmers", tags=["admin"])

_require_read = require_permission("farmers.read")
_require_verify = require_permission("farmers.verify")
_require_suspend = require_permission("farmers.suspend")


def get_farmer_service(db: Session = Depends(get_db)) -> SellerService:
    return SellerService(db)


def get_farmer_document_service(db: Session = Depends(get_db)) -> FarmerDocumentService:
    return FarmerDocumentService(db)


def _to_admin_read(farmer: SellerProfile, farms_count: int) -> AdminSellerRead:
    return AdminSellerRead(
        id=farmer.id,
        user_id=farmer.user_id,
        business_name=farmer.business_name,
        description=farmer.description,
        phone=farmer.user.phone,
        full_name=farmer.user.full_name,
        rating=float(farmer.rating),
        total_sales=float(farmer.total_sales),
        verification_status=farmer.verification_status,
        status=farmer.status,
        farms_count=farms_count,
        created_at=farmer.created_at,
        updated_at=farmer.updated_at,
    )


@router.get(
    "",
    response_model=Page[AdminSellerRead],
    summary="List farmers",
    description="Filter by verification_status/status/min_rating/date range; search by name/phone.",
)
def list_farmers(
    verification_status: VerificationStatus | None = None,
    status: FarmerStatus | None = None,
    min_rating: float | None = Query(None, ge=0, le=5),
    created_after: date | None = None,
    created_before: date | None = None,
    search: str | None = Query(None, max_length=255),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: SellerService = Depends(get_farmer_service),
) -> Page[AdminSellerRead]:
    filters = SellerListFilters(
        verification_status=verification_status,
        status=status,
        min_rating=min_rating,
        created_after=created_after,
        created_before=created_before,
        search=search,
    )
    items, farm_counts, total = service.admin_list(filters, page=page, page_size=page_size)
    return Page.of(
        [_to_admin_read(f, farm_counts.get(f.id, 0)) for f in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/{farmer_id}",
    response_model=AdminSellerRead,
    summary="Farmer details",
    responses={404: {"description": "SELLER_NOT_FOUND"}},
)
def get_farmer(
    farmer_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: SellerService = Depends(get_farmer_service),
) -> AdminSellerRead:
    farmer = service.admin_get(farmer_id)
    return _to_admin_read(farmer, service.farms_count(farmer.id))


@router.patch(
    "/{farmer_id}/verification",
    response_model=AdminSellerRead,
    summary="Approve or reject a farmer",
    description='Body: {"status": "APPROVED"|"REJECTED", "note": "..."}. Logged to admin_actions.',
    responses={404: {"description": "SELLER_NOT_FOUND"}, 422: {"description": "VALIDATION_ERROR"}},
)
def set_verification(
    farmer_id: uuid.UUID,
    payload: SellerVerificationUpdate,
    admin: User = Depends(_require_verify),
    service: SellerService = Depends(get_farmer_service),
) -> AdminSellerRead:
    farmer = service.admin_set_verification(admin, farmer_id, payload)
    return _to_admin_read(farmer, service.farms_count(farmer.id))


@router.patch(
    "/{farmer_id}/status",
    response_model=AdminSellerRead,
    summary="Suspend or unsuspend a farmer",
    description='Body: {"status": "ACTIVE" | "SUSPENDED", "note": "..."}. Logged to admin_actions.',
    responses={404: {"description": "SELLER_NOT_FOUND"}},
)
def set_status(
    farmer_id: uuid.UUID,
    payload: SellerAccountStatusUpdate,
    admin: User = Depends(_require_suspend),
    service: SellerService = Depends(get_farmer_service),
) -> AdminSellerRead:
    farmer = service.admin_set_status(admin, farmer_id, payload)
    return _to_admin_read(farmer, service.farms_count(farmer.id))


@router.get(
    "/{farmer_id}/documents",
    response_model=list[FarmerDocumentRead],
    summary="View a farmer's documents (Phase 11 spec §12)",
)
def get_farmer_documents(
    farmer_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: FarmerDocumentService = Depends(get_farmer_document_service),
) -> list[FarmerDocumentRead]:
    return service.admin_list_for_farmer(farmer_id)


@router.get(
    "/documents/expiring",
    response_model=list[FarmerDocumentRead],
    summary="Documents expiring within N days (default 30) — spec §12's expired-doc alert",
)
def get_expiring_documents(
    days: int = 30,
    _admin: User = Depends(_require_read),
    service: FarmerDocumentService = Depends(get_farmer_document_service),
) -> list[FarmerDocumentRead]:
    return service.admin_list_expiring(days=days)


@router.post(
    "/documents/{document_id}/approve",
    response_model=FarmerDocumentRead,
    summary="Approve a document (Phase 19 spec §15)",
    responses={
        404: {"description": "DOCUMENT_NOT_FOUND"},
        409: {"description": "DOCUMENT_ALREADY_REVIEWED"},
    },
)
def approve_document(
    document_id: uuid.UUID,
    admin: User = Depends(_require_verify),
    service: FarmerDocumentService = Depends(get_farmer_document_service),
) -> FarmerDocumentRead:
    return service.admin_review(document_id, status=DocumentStatus.APPROVED)


@router.post(
    "/documents/{document_id}/reject",
    response_model=FarmerDocumentRead,
    summary="Reject a document (Phase 19 spec §15)",
    responses={
        404: {"description": "DOCUMENT_NOT_FOUND"},
        409: {"description": "DOCUMENT_ALREADY_REVIEWED"},
    },
)
def reject_document(
    document_id: uuid.UUID,
    admin: User = Depends(_require_verify),
    service: FarmerDocumentService = Depends(get_farmer_document_service),
) -> FarmerDocumentRead:
    return service.admin_review(document_id, status=DocumentStatus.REJECTED)

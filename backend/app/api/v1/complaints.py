"""Buyer complaints about a driver, + admin review (Phase 13 spec §57).
Admin endpoints reuse the existing `support.read`/`support.manage`
permissions (a complaint is a support/moderation concern) rather than
adding a new RBAC permission code, which would mean touching Phase 11's
frozen migration seed data for a single new feature."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer, require_permission
from app.models.buyer import BuyerProfile
from app.models.enums import ComplaintStatus
from app.models.user import User
from app.schemas.complaint import ComplaintRead, ComplaintUpdate, DriverComplaintCreate
from app.schemas.pagination import Page
from app.services.complaint_service import ComplaintService

router = APIRouter(prefix="/buyer/complaints", tags=["complaints"])
admin_router = APIRouter(prefix="/admin/complaints", tags=["admin"])

_require_read = require_permission("support.read")
_require_manage = require_permission("support.manage")


def get_complaint_service(db: Session = Depends(get_db)) -> ComplaintService:
    return ComplaintService(db)


@router.post(
    "",
    response_model=ComplaintRead,
    status_code=201,
    summary="File a complaint about the driver on one of my orders",
    responses={404: {"description": "ORDER_NOT_FOUND"}},
)
def file_complaint(
    payload: DriverComplaintCreate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: ComplaintService = Depends(get_complaint_service),
) -> ComplaintRead:
    return ComplaintRead.model_validate(service.file_driver_complaint(buyer, payload))


@router.get("", response_model=list[ComplaintRead], summary="My filed complaints")
def list_my_complaints(
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: ComplaintService = Depends(get_complaint_service),
) -> list[ComplaintRead]:
    return [ComplaintRead.model_validate(c) for c in service.list_for_buyer(buyer)]


@admin_router.get("", response_model=Page[ComplaintRead], summary="List complaints")
def admin_list_complaints(
    status: ComplaintStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: ComplaintService = Depends(get_complaint_service),
) -> Page[ComplaintRead]:
    items, total = service.admin_list(status=status, page=page, page_size=page_size)
    return Page.of(
        [ComplaintRead.model_validate(c) for c in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@admin_router.get(
    "/{complaint_id}",
    response_model=ComplaintRead,
    summary="Complaint detail",
    responses={404: {"description": "COMPLAINT_NOT_FOUND"}},
)
def admin_get_complaint(
    complaint_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: ComplaintService = Depends(get_complaint_service),
) -> ComplaintRead:
    return ComplaintRead.model_validate(service.admin_get(complaint_id))


@admin_router.patch(
    "/{complaint_id}",
    response_model=ComplaintRead,
    summary="Update complaint status / add an admin note",
    responses={404: {"description": "COMPLAINT_NOT_FOUND"}},
)
def admin_update_complaint(
    complaint_id: uuid.UUID,
    payload: ComplaintUpdate,
    _admin: User = Depends(_require_manage),
    service: ComplaintService = Depends(get_complaint_service),
) -> ComplaintRead:
    return ComplaintRead.model_validate(service.admin_update(complaint_id, payload))

"""User self-service data export/deletion requests + admin review (Phase 19
spec §106-107)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user, require_permission
from app.models.enums import DataRequestStatus, DataRequestType
from app.models.user import User
from app.repositories.data_request_repository import DataRequestRepository
from app.schemas.data_request import (
    DataDeletionRequestCreate,
    DataRequestProcessRequest,
    DataRequestRead,
)
from app.schemas.pagination import Page
from app.services.data_request_service import DataRequestService

router = APIRouter(prefix="/users/me", tags=["data-requests"])
admin_router = APIRouter(prefix="/admin/data-requests", tags=["admin"])

_require_manage = require_permission("data_requests.manage")


def get_service(db: Session = Depends(get_db)) -> DataRequestService:
    return DataRequestService(db)


@router.post(
    "/data-export",
    response_model=DataRequestRead,
    status_code=201,
    summary="Request an export of my data (spec §106)",
    responses={409: {"description": "DATA_REQUEST_ALREADY_PENDING"}},
)
def request_export(
    user: User = Depends(get_current_active_user),
    service: DataRequestService = Depends(get_service),
) -> DataRequestRead:
    return DataRequestRead.model_validate(service.request_export(user))


@router.post(
    "/data-deletion",
    response_model=DataRequestRead,
    status_code=201,
    summary="Request account deletion (spec §107) — reviewed by an admin",
    responses={409: {"description": "DATA_REQUEST_ALREADY_PENDING"}},
)
def request_deletion(
    payload: DataDeletionRequestCreate,
    user: User = Depends(get_current_active_user),
    service: DataRequestService = Depends(get_service),
) -> DataRequestRead:
    return DataRequestRead.model_validate(service.request_deletion(user, note=payload.note))


@router.get("/data-requests", response_model=list[DataRequestRead], summary="My data requests")
def list_my_requests(
    user: User = Depends(get_current_active_user),
    service: DataRequestService = Depends(get_service),
) -> list[DataRequestRead]:
    return [DataRequestRead.model_validate(r) for r in service.list_for_user(user.id)]


@admin_router.get("", response_model=Page[DataRequestRead], summary="All data requests")
def admin_list_requests(
    status: DataRequestStatus | None = None,
    type: DataRequestType | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> Page[DataRequestRead]:
    items, total = DataRequestRepository(db).list_admin_paginated(
        status=status, type=type, page=page, page_size=page_size
    )
    return Page.of(
        [DataRequestRead.model_validate(i) for i in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@admin_router.post(
    "/{request_id}/process",
    response_model=DataRequestRead,
    summary="Approve/reject a deletion request",
    responses={
        404: {"description": "DATA_REQUEST_NOT_FOUND"},
        409: {"description": "DATA_REQUEST_ALREADY_PROCESSED"},
    },
)
def process_request(
    request_id: uuid.UUID,
    payload: DataRequestProcessRequest,
    admin: User = Depends(_require_manage),
    service: DataRequestService = Depends(get_service),
) -> DataRequestRead:
    return DataRequestRead.model_validate(
        service.admin_process_deletion(
            request_id, admin_user_id=admin.id, approve=payload.approve, note=payload.note
        )
    )

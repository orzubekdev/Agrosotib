"""Admin escrow visibility + manual release (Phase 18 spec §27-30, Phase 19
spec §27 — the admin surface Phase 18 built the service/model for but never
exposed; see docs/database.md §21's Phase 18 section for the original gap
and docs/database.md §22 for this phase closing it).
"""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.core.exceptions import EscrowNotFoundError
from app.models.enums import EscrowStatus
from app.models.order import Order
from app.models.user import User
from app.repositories.escrow_repository import EscrowRepository
from app.schemas.escrow import EscrowRead
from app.schemas.pagination import Page
from app.services.escrow_service import EscrowService

router = APIRouter(prefix="/admin/escrows", tags=["admin"])

_require_read = require_permission("escrows.read")
_require_manage = require_permission("disputes.manage")


@router.get("", response_model=Page[EscrowRead], summary="All escrows")
def list_escrows(
    status: EscrowStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[EscrowRead]:
    items, total = EscrowRepository(db).list_paginated(
        status=status, page=page, page_size=page_size
    )
    return Page.of(
        [EscrowRead.model_validate(i) for i in items], page=page, page_size=page_size, total=total
    )


@router.get(
    "/{escrow_id}",
    response_model=EscrowRead,
    summary="Escrow detail",
    responses={404: {"description": "ESCROW_NOT_FOUND"}},
)
def get_escrow(
    escrow_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> EscrowRead:
    escrow = EscrowRepository(db).get(escrow_id)
    if escrow is None:
        raise EscrowNotFoundError("Escrow not found")
    return EscrowRead.model_validate(escrow)


@router.post(
    "/{escrow_id}/release",
    response_model=EscrowRead,
    summary="Manually release an escrow now",
    responses={
        404: {"description": "ESCROW_NOT_FOUND"},
        409: {"description": "ESCROW_NOT_RELEASABLE"},
    },
)
def release_escrow(
    escrow_id: uuid.UUID,
    _admin: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> EscrowRead:
    escrow = EscrowRepository(db).get(escrow_id)
    if escrow is None:
        raise EscrowNotFoundError("Escrow not found")
    order = db.get(Order, escrow.order_id)
    released = EscrowService(db).release_now(order)
    db.commit()
    return EscrowRead.model_validate(released)

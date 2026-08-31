"""Missed-event recovery + admin dead-letter visibility (Phase 9 spec §9,
§55-56).

`GET /events` is deliberately scoped to the current user's own orders (buyer
or farmer) rather than a true global firehose — an unscoped cursor over
every order's events would leak every other user's order history (spec
§29 IDOR protection), and nothing in the spec's flow needs a literal
cross-tenant stream. Admins get an unrestricted view.
"""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission, require_role
from app.core.exceptions import OutboxEventNotFoundError
from app.models.enums import UserRole
from app.models.order import Order
from app.models.user import User
from app.repositories.order_event_repository import OrderEventRepository
from app.repositories.outbox_repository import OutboxEventRepository
from app.schemas.event import FailedOutboxEventRead, OrderEventRead
from app.schemas.pagination import Page

router = APIRouter(prefix="/events", tags=["events"])
admin_router = APIRouter(prefix="/admin/events", tags=["admin"])

_require_read = require_permission("system.read")
_require_manage = require_permission("system.manage")


def _order_ids_for_user(db: Session, user: User) -> list[uuid.UUID]:
    stmt = select(Order.id).where(
        (Order.buyer.has(user_id=user.id)) | (Order.farmer.has(user_id=user.id))
    )
    return list(db.scalars(stmt))


@router.get(
    "",
    response_model=list[OrderEventRead],
    summary="Cursor-paginated event feed for my own orders",
    description="Pass `after_id` (an event id you already have) to fetch only newer events.",
)
def list_events(
    after_id: uuid.UUID | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(require_role(UserRole.BUYER, UserRole.FARMER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[OrderEventRead]:
    order_ids = None if user.role == UserRole.ADMIN else _order_ids_for_user(db, user)
    events = OrderEventRepository(db).list_after_cursor(
        order_ids=order_ids, after_id=after_id, limit=limit
    )
    return [OrderEventRead.model_validate(e) for e in events]


@admin_router.get(
    "/failed",
    response_model=Page[FailedOutboxEventRead],
    summary="Outbox events that exhausted their retries (dead letter)",
)
def list_failed_events(
    include_resolved: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[FailedOutboxEventRead]:
    items, total = OutboxEventRepository(db).list_failed_paginated(
        include_resolved=include_resolved, page=page, page_size=page_size
    )
    return Page.of(
        [FailedOutboxEventRead.model_validate(e) for e in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@admin_router.post(
    "/failed/{event_id}/retry",
    response_model=FailedOutboxEventRead,
    summary="Reset a dead-lettered event to PENDING so the outbox worker retries it (spec §43)",
    responses={404: {"description": "OUTBOX_EVENT_NOT_FOUND"}},
)
def retry_failed_event(
    event_id: uuid.UUID,
    user: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> FailedOutboxEventRead:
    repo = OutboxEventRepository(db)
    event = repo.get(event_id)
    if event is None:
        raise OutboxEventNotFoundError("Event not found")
    event = repo.retry(event)
    db.commit()
    return FailedOutboxEventRead.model_validate(event)


@admin_router.post(
    "/failed/{event_id}/resolve",
    response_model=FailedOutboxEventRead,
    summary="Acknowledge a dead-lettered event without retrying it (spec §43)",
    responses={404: {"description": "OUTBOX_EVENT_NOT_FOUND"}},
)
def resolve_failed_event(
    event_id: uuid.UUID,
    user: User = Depends(_require_manage),
    db: Session = Depends(get_db),
) -> FailedOutboxEventRead:
    repo = OutboxEventRepository(db)
    event = repo.get(event_id)
    if event is None:
        raise OutboxEventNotFoundError("Event not found")
    event = repo.resolve(event)
    db.commit()
    return FailedOutboxEventRead.model_validate(event)

"""Order-scoped missed-event catch-up, the admin realtime dashboard, and the
buyer/driver live map view (Phase 9 spec §38-40, §48-49, §55).
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user, require_permission
from app.core.exceptions import ForbiddenError, OrderNotFoundError
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.order_event_repository import OrderEventRepository
from app.repositories.order_repository import OrderRepository
from app.schemas.event import OrderEventRead
from app.schemas.tracking import AdminRealtimeSummaryRead
from app.services.realtime_service import RealtimeService
from app.services.websocket_service import WebSocketService

router = APIRouter(prefix="/orders", tags=["tracking"])
admin_router = APIRouter(prefix="/admin/realtime", tags=["admin"])

_require_dashboard = require_permission("dashboard.read")


@router.get(
    "/{order_id}/events",
    response_model=list[OrderEventRead],
    summary="Missed-event catch-up for one order",
    description="Pass `after` (an ISO timestamp of the last event you already have) to skip it.",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "ORDER_NOT_FOUND"}},
)
def get_order_events(
    order_id: uuid.UUID,
    after: datetime | None = Query(None),
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[OrderEventRead]:
    if OrderRepository(db).get(order_id) is None:
        raise OrderNotFoundError("Order not found")
    if user.role != UserRole.ADMIN and not WebSocketService(db).is_order_participant(
        order_id, user
    ):
        raise ForbiddenError("You do not have access to this order's events")

    events = OrderEventRepository(db).list_for_order(order_id, after=after)
    return [OrderEventRead.model_validate(e) for e in events]


@admin_router.get(
    "",
    response_model=AdminRealtimeSummaryRead,
    summary="Admin realtime dashboard summary (spec §49 cards)",
)
def admin_realtime_summary(
    user: User = Depends(_require_dashboard),
    db: Session = Depends(get_db),
) -> AdminRealtimeSummaryRead:
    return RealtimeService(db).admin_summary()

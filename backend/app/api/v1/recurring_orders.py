"""Recurring/standing-order architecture (Phase 17 spec §89-91) — CRUD
only, no auto-scheduling yet."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer
from app.models.buyer import BuyerProfile
from app.schemas.pagination import Page
from app.schemas.recurring_order import (
    RecurringOrderCreate,
    RecurringOrderProductSummary,
    RecurringOrderRead,
    RecurringOrderUpdate,
)
from app.services.recurring_order_service import RecurringOrderService

router = APIRouter(prefix="/recurring-orders", tags=["recurring-orders"])


def get_service(db: Session = Depends(get_db)) -> RecurringOrderService:
    return RecurringOrderService(db)


def _to_read(ro) -> RecurringOrderRead:
    return RecurringOrderRead(
        id=ro.id,
        buyer_id=ro.buyer_id,
        product_id=ro.product_id,
        product=RecurringOrderProductSummary(
            id=ro.product.id, name=ro.product.name, slug=ro.product.slug, unit=ro.product.unit.value
        ),
        quantity=float(ro.quantity),
        delivery_address_id=ro.delivery_address_id,
        frequency=ro.frequency,
        schedule_day=ro.schedule_day,
        status=ro.status,
        next_run_at=ro.next_run_at,
        created_at=ro.created_at,
        updated_at=ro.updated_at,
    )


@router.post(
    "", response_model=RecurringOrderRead, status_code=201, summary="Create a recurring order"
)
def create_recurring_order(
    payload: RecurringOrderCreate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RecurringOrderService = Depends(get_service),
) -> RecurringOrderRead:
    return _to_read(service.create(buyer, payload))


@router.get("", response_model=Page[RecurringOrderRead], summary="My recurring orders")
def list_recurring_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RecurringOrderService = Depends(get_service),
) -> Page[RecurringOrderRead]:
    items, total = service.list_for_buyer(buyer, page=page, page_size=page_size)
    return Page.of([_to_read(r) for r in items], page=page, page_size=page_size, total=total)


@router.get(
    "/{recurring_order_id}",
    response_model=RecurringOrderRead,
    summary="Recurring order detail",
    responses={404: {"description": "RECURRING_ORDER_NOT_FOUND"}},
)
def get_recurring_order(
    recurring_order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RecurringOrderService = Depends(get_service),
) -> RecurringOrderRead:
    return _to_read(service.get(buyer, recurring_order_id))


@router.patch(
    "/{recurring_order_id}",
    response_model=RecurringOrderRead,
    summary="Pause/resume/cancel or adjust quantity",
    responses={404: {"description": "RECURRING_ORDER_NOT_FOUND"}},
)
def update_recurring_order(
    recurring_order_id: uuid.UUID,
    payload: RecurringOrderUpdate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RecurringOrderService = Depends(get_service),
) -> RecurringOrderRead:
    return _to_read(service.update(buyer, recurring_order_id, payload))

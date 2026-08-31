"""Admin order management (Phase 11 spec §19-21)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import AdminPrincipal, require_admin_principal
from app.core.request_utils import client_ip
from app.models.delivery import DeliveryRequest
from app.models.enums import DeliveryRequestStatus, OrderStatus, PaymentStatus
from app.models.order import Order
from app.schemas.order import (
    AdminOrderListItem,
    AdminOrderRead,
    OrderItemRead,
    OrderStatusHistoryRead,
)
from app.schemas.pagination import Page
from app.services.audit_service import AuditService
from app.services.order_service import OrderService

router = APIRouter(prefix="/admin/orders", tags=["admin"])

_require_read = require_admin_principal("orders.read")
_require_cancel = require_admin_principal("orders.cancel")


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


def _latest_payment_status(order: Order) -> str | None:
    if not order.payments:
        return None
    return max(order.payments, key=lambda p: p.created_at).status.value


def _active_driver_id(delivery_request: DeliveryRequest | None) -> uuid.UUID | None:
    if delivery_request is None:
        return None
    active = [a for a in delivery_request.assignments if a.cancelled_at is None]
    if not active:
        return None
    return max(active, key=lambda a: a.assigned_at).driver_id


def _to_list_item(order: Order) -> AdminOrderListItem:
    return AdminOrderListItem(
        id=order.id,
        order_group_id=order.order_group_id,
        order_number=order.order_number,
        status=order.status,
        buyer_company_name=order.buyer.company_name,
        farmer_business_name=order.farmer.business_name,
        total_amount=float(order.total_amount),
        currency=order.currency,
        delivery_method=order.delivery_method,
        created_at=order.created_at,
    )


def _to_admin_read(order: Order) -> AdminOrderRead:
    return AdminOrderRead(
        id=order.id,
        order_group_id=order.order_group_id,
        order_number=order.order_number,
        status=order.status,
        buyer_id=order.buyer_id,
        buyer_company_name=order.buyer.company_name,
        farmer_id=order.farmer_id,
        farmer_business_name=order.farmer.business_name,
        items=[OrderItemRead.model_validate(i) for i in order.items],
        subtotal=float(order.subtotal),
        delivery_fee=float(order.delivery_fee),
        platform_fee=float(order.platform_fee),
        total_amount=float(order.total_amount),
        currency=order.currency,
        delivery_method=order.delivery_method,
        pickup_address=order.pickup_address,
        delivery_address=order.delivery_address,
        buyer_note=order.buyer_note,
        farmer_note=order.farmer_note,
        cancellation_reason=order.cancellation_reason,
        status_history=[OrderStatusHistoryRead.model_validate(h) for h in order.status_history],
        payment_status=_latest_payment_status(order),
        delivery_status=order.delivery_request.status.value if order.delivery_request else None,
        driver_id=_active_driver_id(order.delivery_request),
        created_at=order.created_at,
        confirmed_at=order.confirmed_at,
        cancelled_at=order.cancelled_at,
        completed_at=order.completed_at,
    )


@router.get("", response_model=Page[AdminOrderListItem], summary="List orders")
def list_orders(
    status: OrderStatus | None = None,
    buyer_id: uuid.UUID | None = None,
    farmer_id: uuid.UUID | None = None,
    payment_status: PaymentStatus | None = None,
    delivery_status: DeliveryRequestStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(None, max_length=50),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _principal: AdminPrincipal = Depends(_require_read),
    service: OrderService = Depends(get_order_service),
) -> Page[AdminOrderListItem]:
    items, total = service.admin_list_orders(
        status=status,
        buyer_id=buyer_id,
        farmer_id=farmer_id,
        payment_status=payment_status,
        delivery_status=delivery_status,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
    )
    return Page.of([_to_list_item(o) for o in items], page=page, page_size=page_size, total=total)


@router.get(
    "/{order_id}",
    response_model=AdminOrderRead,
    summary="Order detail (admin)",
    responses={404: {"description": "ORDER_NOT_FOUND"}},
)
def get_order(
    order_id: uuid.UUID,
    _principal: AdminPrincipal = Depends(_require_read),
    service: OrderService = Depends(get_order_service),
) -> AdminOrderRead:
    return _to_admin_read(service.admin_get_order(order_id))


@router.post(
    "/{order_id}/cancel",
    response_model=AdminOrderRead,
    summary="Manually cancel an order",
    responses={
        400: {"description": "INVALID_CANCELLATION"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def cancel_order(
    order_id: uuid.UUID,
    request: Request,
    note: str | None = None,
    principal: AdminPrincipal = Depends(_require_cancel),
    service: OrderService = Depends(get_order_service),
    db: Session = Depends(get_db),
) -> AdminOrderRead:
    before = service.admin_get_order(order_id)
    order = service.admin_cancel_order(principal.user.id, order_id, note=note)
    AuditService(db).log(
        principal,
        action="ORDER_CANCELLED",
        entity_type="order",
        entity_id=order.id,
        old_value={"status": before.status.value},
        new_value={"status": order.status.value, "note": note},
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return _to_admin_read(order)

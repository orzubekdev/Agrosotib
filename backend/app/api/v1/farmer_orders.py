"""Farmer order management — list/detail + accept/reject/preparing/ready
(Phase 7 spec §16-20)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_farmer_profile
from app.models.enums import OrderStatus
from app.models.farmer import FarmerProfile
from app.schemas.order import (
    FarmerOrderListItem,
    FarmerOrderRead,
    OrderRejectRequest,
    PickupCodeConfirmRequest,
)
from app.schemas.pagination import Page
from app.services.order_service import OrderService

router = APIRouter(prefix="/farmer/orders", tags=["farmer-orders"])


def get_order_service(db: Session = Depends(get_db)) -> OrderService:
    return OrderService(db)


@router.get("", response_model=Page[FarmerOrderListItem], summary="List my orders")
def list_orders(
    status: OrderStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: OrderService = Depends(get_order_service),
) -> Page[FarmerOrderListItem]:
    return service.list_farmer_orders(
        farmer, status=status, date_from=date_from, date_to=date_to, page=page, page_size=page_size
    )


@router.get(
    "/{order_id}",
    response_model=FarmerOrderRead,
    summary="Order detail",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "ORDER_NOT_FOUND"}},
)
def get_order(
    order_id: uuid.UUID,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: OrderService = Depends(get_order_service),
) -> FarmerOrderRead:
    return service.get_farmer_order(farmer, order_id)


@router.post(
    "/{order_id}/accept",
    response_model=FarmerOrderRead,
    summary="Accept an order",
    description="CONFIRMED -> FARMER_ACCEPTED. Requires the buyer to have already paid.",
    responses={
        400: {"description": "INVALID_ORDER_TRANSITION"},
        403: {"description": "FORBIDDEN"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def accept_order(
    order_id: uuid.UUID,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: OrderService = Depends(get_order_service),
) -> FarmerOrderRead:
    return service.accept_order(farmer, order_id)


@router.post(
    "/{order_id}/reject",
    response_model=FarmerOrderRead,
    summary="Reject an order",
    description="Only a PENDING order can be rejected. Restores any decremented stock.",
    responses={
        400: {"description": "INVALID_ORDER_TRANSITION"},
        403: {"description": "FORBIDDEN"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def reject_order(
    order_id: uuid.UUID,
    payload: OrderRejectRequest,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: OrderService = Depends(get_order_service),
) -> FarmerOrderRead:
    return service.reject_order(farmer, order_id, payload)


@router.post(
    "/{order_id}/preparing",
    response_model=FarmerOrderRead,
    summary="Mark an order as being prepared",
    responses={
        400: {"description": "INVALID_ORDER_TRANSITION"},
        403: {"description": "FORBIDDEN"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def mark_preparing(
    order_id: uuid.UUID,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: OrderService = Depends(get_order_service),
) -> FarmerOrderRead:
    return service.mark_preparing(farmer, order_id)


@router.post(
    "/{order_id}/ready",
    response_model=FarmerOrderRead,
    summary="Mark an order ready for pickup/delivery",
    description=(
        "PICKUP notifies the buyer; AGROSOTIB_DRIVER moves the order into DRIVER_SEARCHING and "
        "runs the matching engine, offering the delivery to the top-ranked eligible drivers "
        "(each notified over WebSocket's driver:{id} channel and via a NEW_DRIVER_JOB "
        "notification)."
    ),
    responses={
        400: {"description": "INVALID_ORDER_TRANSITION"},
        403: {"description": "FORBIDDEN"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def mark_ready(
    order_id: uuid.UUID,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: OrderService = Depends(get_order_service),
) -> FarmerOrderRead:
    return service.mark_ready(farmer, order_id)


@router.post(
    "/{order_id}/complete-pickup",
    response_model=FarmerOrderRead,
    summary="Confirm a buyer picked up their order (spec §69-70)",
    description=(
        "Only for DeliveryMethod.PICKUP orders in READY_FOR_PICKUP. The buyer shows the farmer "
        "the pickup code sent to them when the order became ready; entering it here completes "
        "the order directly (no separate delivery leg)."
    ),
    responses={
        400: {
            "description": (
                "INVALID_ORDER_TRANSITION, PICKUP_CODE_NOT_ISSUED, or INVALID_PICKUP_CODE"
            )
        },
        403: {"description": "FORBIDDEN"},
        404: {"description": "ORDER_NOT_FOUND"},
        429: {"description": "PICKUP_CODE_ATTEMPTS_EXCEEDED"},
    },
)
def complete_pickup(
    order_id: uuid.UUID,
    payload: PickupCodeConfirmRequest,
    farmer: FarmerProfile = Depends(get_current_farmer_profile),
    service: OrderService = Depends(get_order_service),
) -> FarmerOrderRead:
    return service.complete_pickup(farmer, order_id, pickup_code=payload.pickup_code)

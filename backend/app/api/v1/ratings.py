"""Post-delivery ratings — buyer rates farmer and/or driver (Phase 8 spec
§40-41)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_buyer
from app.models.buyer import BuyerProfile
from app.schemas.rating import RatableTarget, RatingCreate, RatingRead
from app.services.rating_service import RatingService

router = APIRouter(prefix="/ratings", tags=["ratings"])


def get_rating_service(db: Session = Depends(get_db)) -> RatingService:
    return RatingService(db)


@router.get(
    "/ratable/{order_id}",
    response_model=list[RatableTarget],
    summary="Who can I still rate for this order?",
    description="Empty until the order is COMPLETED.",
    responses={404: {"description": "ORDER_NOT_FOUND"}},
)
def get_ratable_targets(
    order_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    service: RatingService = Depends(get_rating_service),
) -> list[RatableTarget]:
    return service.ratable_targets(buyer, order_id)


@router.post(
    "",
    response_model=RatingRead,
    status_code=201,
    summary="Rate a farmer or driver for a completed order",
    responses={
        400: {"description": "INVALID_RATING"},
        404: {"description": "ORDER_NOT_FOUND"},
        409: {"description": "DUPLICATE_RATING"},
    },
)
def create_rating(
    payload: RatingCreate,
    buyer: BuyerProfile = Depends(require_buyer),
    service: RatingService = Depends(get_rating_service),
) -> RatingRead:
    return service.rate(buyer, payload)

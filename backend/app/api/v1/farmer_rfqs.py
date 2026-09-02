"""B2B negotiation — farmer-facing side (Phase 17 spec §84-88): browse open
RFQs on the farmer's own products, submit a quote."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_seller_profile
from app.models.farmer import SellerProfile
from app.schemas.pagination import Page
from app.schemas.rfq import QuoteCreate, QuoteRead, RfqRead, to_quote_read, to_rfq_read
from app.services.rfq_service import RfqService

router = APIRouter(prefix="/farmer/rfqs", tags=["farmer-rfqs"])


def get_rfq_service(db: Session = Depends(get_db)) -> RfqService:
    return RfqService(db)


@router.get("", response_model=Page[RfqRead], summary="Open RFQs on my products")
def list_open_rfqs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: RfqService = Depends(get_rfq_service),
) -> Page[RfqRead]:
    items, total = service.list_open_for_farmer(farmer, page=page, page_size=page_size)
    return Page.of([to_rfq_read(r) for r in items], page=page, page_size=page_size, total=total)


@router.post(
    "/{rfq_id}/quotes",
    response_model=QuoteRead,
    status_code=201,
    summary="Submit a quote on an RFQ",
    responses={
        403: {"description": "FORBIDDEN"},
        404: {"description": "RFQ_NOT_FOUND"},
        409: {"description": "RFQ_NOT_RESPONDABLE"},
    },
)
def create_quote(
    rfq_id: uuid.UUID,
    payload: QuoteCreate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: RfqService = Depends(get_rfq_service),
) -> QuoteRead:
    return to_quote_read(service.create_quote(farmer, rfq_id, payload))

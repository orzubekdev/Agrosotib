"""B2B negotiation — buyer-facing RFQ/Quote flow (Phase 17 spec §83-88,
§122-123). Farmer-facing endpoints (list open RFQs, submit a quote) live
in `farmer_rfqs.py` under `/farmer/rfqs`, mirroring the existing
`/buyer/orders` vs `/farmer/orders` namespace split."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_active_buyer
from app.models.buyer import BuyerProfile
from app.schemas.order import BuyerOrderRead
from app.schemas.pagination import Page
from app.schemas.rfq import (
    QuoteAcceptRequest,
    QuoteRead,
    RfqCreate,
    RfqRead,
    to_quote_read,
    to_rfq_read,
)
from app.services.order_service import _to_buyer_order_read
from app.services.rfq_service import RfqService

router = APIRouter(prefix="/rfqs", tags=["rfqs"])
quotes_router = APIRouter(prefix="/quotes", tags=["rfqs"])


def get_rfq_service(db: Session = Depends(get_db)) -> RfqService:
    return RfqService(db)


@router.post("", response_model=RfqRead, status_code=201, summary="Create an RFQ")
def create_rfq(
    payload: RfqCreate,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RfqService = Depends(get_rfq_service),
) -> RfqRead:
    return to_rfq_read(service.create_rfq(buyer, payload))


@router.get("", response_model=Page[RfqRead], summary="My RFQs")
def list_rfqs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RfqService = Depends(get_rfq_service),
) -> Page[RfqRead]:
    items, total = service.list_for_buyer(buyer, page=page, page_size=page_size)
    return Page.of([to_rfq_read(r) for r in items], page=page, page_size=page_size, total=total)


@router.get(
    "/{rfq_id}",
    response_model=RfqRead,
    summary="RFQ detail",
    responses={404: {"description": "RFQ_NOT_FOUND"}, 403: {"description": "FORBIDDEN"}},
)
def get_rfq(
    rfq_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RfqService = Depends(get_rfq_service),
) -> RfqRead:
    return to_rfq_read(service.get_for_buyer(buyer, rfq_id))


@router.post(
    "/{rfq_id}/cancel",
    response_model=RfqRead,
    summary="Cancel an RFQ",
    responses={
        404: {"description": "RFQ_NOT_FOUND"},
        409: {"description": "RFQ_NOT_RESPONDABLE"},
    },
)
def cancel_rfq(
    rfq_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RfqService = Depends(get_rfq_service),
) -> RfqRead:
    return to_rfq_read(service.cancel_rfq(buyer, rfq_id))


@router.get(
    "/{rfq_id}/quotes",
    response_model=list[QuoteRead],
    summary="Quotes received on my RFQ",
    responses={404: {"description": "RFQ_NOT_FOUND"}, 403: {"description": "FORBIDDEN"}},
)
def list_quotes(
    rfq_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RfqService = Depends(get_rfq_service),
) -> list[QuoteRead]:
    return [to_quote_read(q) for q in service.list_quotes_for_rfq(buyer, rfq_id)]


@quotes_router.post(
    "/{quote_id}/accept",
    response_model=BuyerOrderRead,
    summary="Accept a quote — creates the order",
    responses={
        404: {"description": "QUOTE_NOT_FOUND"},
        409: {"description": "QUOTE_NOT_RESPONDABLE"},
    },
)
def accept_quote(
    quote_id: uuid.UUID,
    payload: QuoteAcceptRequest = QuoteAcceptRequest(),
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RfqService = Depends(get_rfq_service),
) -> BuyerOrderRead:
    order = service.accept_quote(buyer, quote_id, payload)
    return _to_buyer_order_read(order)


@quotes_router.post(
    "/{quote_id}/reject",
    response_model=QuoteRead,
    summary="Reject a quote",
    responses={
        404: {"description": "QUOTE_NOT_FOUND"},
        409: {"description": "QUOTE_NOT_RESPONDABLE"},
    },
)
def reject_quote(
    quote_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_active_buyer),
    service: RfqService = Depends(get_rfq_service),
) -> QuoteRead:
    return to_quote_read(service.reject_quote(buyer, quote_id))

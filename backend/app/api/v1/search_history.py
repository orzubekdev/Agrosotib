"""Buyer search-query history (Phase 12 spec §7)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_buyer
from app.models.buyer import BuyerProfile
from app.schemas.base import MessageResponse
from app.schemas.search_history import SearchHistoryRead
from app.services.search_history_service import SearchHistoryService

router = APIRouter(prefix="/buyer/search-history", tags=["search-history"])


def get_search_history_service(db: Session = Depends(get_db)) -> SearchHistoryService:
    return SearchHistoryService(db)


@router.get("", response_model=list[SearchHistoryRead], summary="My recent searches")
def list_history(
    limit: int = Query(10, ge=1, le=50),
    buyer: BuyerProfile = Depends(require_buyer),
    service: SearchHistoryService = Depends(get_search_history_service),
) -> list[SearchHistoryRead]:
    return service.list_recent(buyer.id, limit=limit)


@router.delete(
    "/{history_id}",
    response_model=MessageResponse,
    summary="Delete one search history entry",
    responses={404: {"description": "SEARCH_HISTORY_NOT_FOUND"}},
)
def delete_history_entry(
    history_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    service: SearchHistoryService = Depends(get_search_history_service),
) -> MessageResponse:
    service.delete(buyer.id, history_id)
    return MessageResponse(message="Search history entry deleted")


@router.delete("", response_model=MessageResponse, summary="Clear all my search history")
def clear_history(
    buyer: BuyerProfile = Depends(require_buyer),
    service: SearchHistoryService = Depends(get_search_history_service),
) -> MessageResponse:
    service.clear(buyer.id)
    return MessageResponse(message="Search history cleared")

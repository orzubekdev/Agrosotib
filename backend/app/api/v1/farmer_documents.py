"""Farmer document upload (Phase 11 spec §12) — mirrors driver_vehicles.py's
document endpoints (Phase 8)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_seller_profile
from app.models.farmer import SellerProfile
from app.schemas.base import MessageResponse
from app.schemas.farmer_document import FarmerDocumentCreate, FarmerDocumentRead
from app.services.farmer_document_service import FarmerDocumentService

router = APIRouter(prefix="/farmer/documents", tags=["farmer"])


def get_farmer_document_service(db: Session = Depends(get_db)) -> FarmerDocumentService:
    return FarmerDocumentService(db)


@router.post("", response_model=FarmerDocumentRead, status_code=201, summary="Upload a document")
def upload_document(
    payload: FarmerDocumentCreate,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmerDocumentService = Depends(get_farmer_document_service),
) -> FarmerDocumentRead:
    return service.upload(farmer, payload)


@router.get("", response_model=list[FarmerDocumentRead], summary="My documents")
def list_documents(
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmerDocumentService = Depends(get_farmer_document_service),
) -> list[FarmerDocumentRead]:
    return service.list_for_farmer(farmer)


@router.delete(
    "/{document_id}",
    response_model=MessageResponse,
    summary="Delete a document",
    responses={404: {"description": "FARMER_DOCUMENT_NOT_FOUND"}},
)
def delete_document(
    document_id: uuid.UUID,
    farmer: SellerProfile = Depends(get_current_seller_profile),
    service: FarmerDocumentService = Depends(get_farmer_document_service),
) -> MessageResponse:
    service.delete(farmer, document_id)
    return MessageResponse(message="Document deleted")

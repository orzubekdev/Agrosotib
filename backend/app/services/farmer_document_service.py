"""Farmer document upload (farmer-facing) + admin viewing/expiry alerts
(Phase 11 spec §12). Mirrors `VehicleService`'s document methods (Phase 8)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import DocumentAlreadyReviewedError, FarmerDocumentNotFoundError
from app.models.enums import DocumentStatus
from app.models.farmer import FarmerProfile
from app.models.farmer_document import FarmerDocument
from app.repositories.farmer_document_repository import FarmerDocumentRepository
from app.schemas.farmer_document import FarmerDocumentCreate


class FarmerDocumentService:
    def __init__(self, db: Session):
        self.db = db
        self.documents = FarmerDocumentRepository(db)

    def upload(self, farmer: FarmerProfile, payload: FarmerDocumentCreate) -> FarmerDocument:
        document = FarmerDocument(
            farmer_id=farmer.id,
            document_type=payload.document_type,
            document_number=payload.document_number,
            file_url=payload.file_url,
            expires_at=payload.expires_at,
        )
        self.documents.create(document)
        self.db.commit()
        return document

    def list_for_farmer(self, farmer: FarmerProfile) -> list[FarmerDocument]:
        return self.documents.list_by_farmer(farmer.id)

    def delete(self, farmer: FarmerProfile, document_id: uuid.UUID) -> None:
        document = self.documents.get_owned(document_id, farmer.id)
        if document is None:
            raise FarmerDocumentNotFoundError("Document not found")
        self.documents.delete(document)
        self.db.commit()

    # -- admin --------------------------------------------------------------

    def admin_list_for_farmer(self, farmer_id: uuid.UUID) -> list[FarmerDocument]:
        return self.documents.list_by_farmer(farmer_id)

    def admin_list_expiring(self, *, days: int = 30) -> list[FarmerDocument]:
        return self.documents.list_expiring_within(days)

    def admin_review(self, document_id: uuid.UUID, *, status: DocumentStatus) -> FarmerDocument:
        """Phase 19 spec §15 — the document-level approve/reject action
        that never existed before this phase (only farmer-level
        verification did; see docs/database.md §22)."""
        document = self.documents.get(document_id)
        if document is None:
            raise FarmerDocumentNotFoundError("Document not found")
        if document.status != DocumentStatus.PENDING:
            raise DocumentAlreadyReviewedError(f"Document is already {document.status}")
        document.status = status
        self.db.commit()
        return document

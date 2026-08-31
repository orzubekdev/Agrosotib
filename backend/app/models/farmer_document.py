import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import DocumentStatus, FarmerDocumentType


class FarmerDocument(UUIDMixin, TimestampMixin, Base):
    """Mirrors `VehicleDocument` (Phase 8) — farmers had no document upload
    at all before Phase 11 (spec §12). `file_url` is client-supplied (the
    same "upload elsewhere, hand us the URL" pattern `VehicleDocumentCreate`
    already uses), not a multipart endpoint on this router."""

    __tablename__ = "farmer_documents"

    farmer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_type: Mapped[FarmerDocumentType] = mapped_column(
        Enum(FarmerDocumentType, name="farmer_document_type"), nullable=False
    )
    document_number: Mapped[str | None] = mapped_column(String(100))
    file_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status"), nullable=False, default=DocumentStatus.PENDING
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    farmer: Mapped["FarmerProfile"] = relationship()

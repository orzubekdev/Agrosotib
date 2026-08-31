import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.farmer_document import FarmerDocument
from app.repositories.base import BaseRepository


class FarmerDocumentRepository(BaseRepository[FarmerDocument]):
    model = FarmerDocument

    def list_by_farmer(self, farmer_id: uuid.UUID) -> list[FarmerDocument]:
        return list(
            self.db.scalars(
                select(FarmerDocument)
                .where(FarmerDocument.farmer_id == farmer_id)
                .order_by(FarmerDocument.created_at.desc())
            )
        )

    def get_owned(self, document_id: uuid.UUID, farmer_id: uuid.UUID) -> FarmerDocument | None:
        return self.db.scalars(
            select(FarmerDocument).where(
                FarmerDocument.id == document_id, FarmerDocument.farmer_id == farmer_id
            )
        ).first()

    def list_expiring_within(self, days: int) -> list[FarmerDocument]:
        """Expired-document alert (spec §12) — mirrors
        `VehicleRepository.has_expired_document`'s intent but returns the
        full shortlist rather than a per-vehicle boolean, since this feeds
        an admin list view, not a matching-time gate."""
        cutoff = datetime.now(UTC) + timedelta(days=days)
        return list(
            self.db.scalars(
                select(FarmerDocument)
                .where(FarmerDocument.expires_at.is_not(None), FarmerDocument.expires_at <= cutoff)
                .order_by(FarmerDocument.expires_at)
            )
        )

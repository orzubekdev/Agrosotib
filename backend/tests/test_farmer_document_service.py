"""Farmer document upload + admin viewing/expiry alert (Phase 11 spec §12,
tests #5). DB required."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.exceptions import FarmerDocumentNotFoundError
from app.models.enums import FarmerDocumentType
from app.schemas.farmer_document import FarmerDocumentCreate
from app.services.farmer_document_service import FarmerDocumentService
from tests.factories import make_farmer


def test_upload_document_for_own_farmer_profile(db):
    farmer = make_farmer(db)
    db.commit()
    service = FarmerDocumentService(db)
    document = service.upload(
        farmer,
        FarmerDocumentCreate(
            document_type=FarmerDocumentType.BUSINESS_DOCUMENT,
            file_url="https://example.com/doc.pdf",
        ),
    )
    assert document.farmer_id == farmer.id


def test_farmer_cannot_delete_another_farmers_document(db):
    farmer_a = make_farmer(db)
    farmer_b = make_farmer(db)
    db.commit()
    service = FarmerDocumentService(db)
    document = service.upload(
        farmer_a, FarmerDocumentCreate(document_type=FarmerDocumentType.ID, file_url="x")
    )
    with pytest.raises(FarmerDocumentNotFoundError):
        service.delete(farmer_b, document.id)


def test_admin_list_expiring_finds_documents_within_the_window(db):
    farmer = make_farmer(db)
    db.commit()
    service = FarmerDocumentService(db)
    soon = datetime.now(UTC) + timedelta(days=5)
    far = datetime.now(UTC) + timedelta(days=200)
    expiring = service.upload(
        farmer,
        FarmerDocumentCreate(
            document_type=FarmerDocumentType.FARM_CERTIFICATE, file_url="x", expires_at=soon
        ),
    )
    service.upload(
        farmer,
        FarmerDocumentCreate(
            document_type=FarmerDocumentType.FARM_CERTIFICATE, file_url="y", expires_at=far
        ),
    )

    results = service.admin_list_expiring(days=30)
    ids = {d.id for d in results}
    assert expiring.id in ids
    assert len(ids) == 1

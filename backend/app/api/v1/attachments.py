"""Signed-URL attachment serving (Phase 14 spec §19) — deliberately NOT
behind `get_current_active_user`: a signed URL must work from a plain
`<img src>` tag, which can't attach an Authorization header. The HMAC
signature + expiry (`sign_attachment_url`/`verify_attachment_signature`)
is the entire access control for this endpoint."""

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.attachment_service import AttachmentService

router = APIRouter(prefix="/attachments", tags=["conversations"])


def get_attachment_service(db: Session = Depends(get_db)) -> AttachmentService:
    return AttachmentService(db)


@router.get(
    "/{attachment_id}",
    summary="Fetch a message attachment via a short-lived signed URL",
    responses={
        403: {"description": "INVALID_ATTACHMENT_SIGNATURE"},
        404: {"description": "ATTACHMENT_NOT_FOUND"},
    },
)
def get_attachment(
    attachment_id: uuid.UUID,
    expires: int = Query(...),
    sig: str = Query(...),
    service: AttachmentService = Depends(get_attachment_service),
) -> Response:
    content, content_type = service.get_file(attachment_id, expires=expires, sig=sig)
    return Response(content=content, media_type=content_type)

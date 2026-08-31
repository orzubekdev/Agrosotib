"""Global admin search (Phase 11 spec §47)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.user import User
from app.schemas.admin import AdminSearchResult
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin/search", tags=["admin"])

_require_search = require_permission("search.read")


@router.get("", response_model=AdminSearchResult, summary="Search users/orders/products/etc.")
def search(
    q: str = Query(..., min_length=1, max_length=255),
    _admin: User = Depends(_require_search),
    db: Session = Depends(get_db),
) -> AdminSearchResult:
    return AdminService(db).search(q)

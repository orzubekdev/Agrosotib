"""Admin dashboard (Phase 11 spec §5). Realtime stats (§6) already exist at
`GET /admin/realtime` (Phase 9, `tracking.py`) — this is the static-refresh
overview card grid, a separate concern."""

import redis
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import require_permission
from app.core.redis import get_redis
from app.models.user import User
from app.schemas.admin import AdminDashboardRead
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin/dashboard", tags=["admin"])

_require_dashboard = require_permission("dashboard.read")
_CACHE_KEY = "admin:dashboard:overview"


@router.get("", response_model=AdminDashboardRead, summary="Admin dashboard overview")
def dashboard(
    _admin: User = Depends(_require_dashboard),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> AdminDashboardRead:
    # Phase 19 spec §144 — short TTL, not a long-lived cache: spec §3/§141
    # want this "realtime" and under 1s, so this trades an at-most-a-few-
    # seconds-stale read for far fewer DB hits under repeated dashboard
    # polling, never a genuinely stale one.
    cached = redis_client.get(_CACHE_KEY)
    if cached is not None:
        return AdminDashboardRead.model_validate_json(cached)

    result = AdminService(db).dashboard()
    redis_client.set(
        _CACHE_KEY,
        result.model_dump_json(),
        ex=get_settings().admin_dashboard_cache_ttl_seconds,
    )
    return result

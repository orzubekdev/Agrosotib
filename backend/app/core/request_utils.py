import redis
from fastapi import Depends, Request

from app.core.config import get_settings
from app.core.exceptions import SearchRateLimitError
from app.core.redis import get_redis
from app.services.rate_limit_service import RateLimitService


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def require_search_rate_limit(
    request: Request, redis_client: redis.Redis = Depends(get_redis)
) -> None:
    """Phase 20 spec §50 — search is public/unauthenticated, so IP is the
    only identity available to key a limit on. Shared by every full-text
    search/suggestion endpoint (`/products/search*`, `/marketplace/search*`)
    rather than each re-implementing the same check."""
    ip = client_ip(request) or "unknown"
    settings = get_settings()
    if not RateLimitService(redis_client).hit(
        f"ratelimit:search:ip:{ip}", limit=settings.search_rate_limit_per_minute, window_seconds=60
    ):
        raise SearchRateLimitError("Too many search requests — slow down and try again")

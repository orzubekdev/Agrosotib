import redis

from app.core.config import get_settings

settings = get_settings()

# redis-py's client is thread-safe and pools connections internally, so one
# module-level instance is shared across requests instead of reconnecting
# per-request.
redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)


def get_redis() -> redis.Redis:
    """FastAPI dependency."""
    return redis_client

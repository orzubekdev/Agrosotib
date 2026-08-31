"""Generic fixed-window rate limiter on Redis — reused by OTP send/verify and
can be reused for any other endpoint later (Phase 3 spec §21: "Architecture
reusable bo'lsin")."""

import redis


class RateLimitService:
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client

    def hit(self, key: str, *, limit: int, window_seconds: int) -> bool:
        """Increment the counter for `key` and report whether the caller is
        still within `limit` for this `window_seconds`. The window starts on
        the first hit and is fixed (not sliding) — simple and adequate for
        auth-endpoint throttling."""
        pipe = self.redis.pipeline()
        pipe.incr(key)
        pipe.ttl(key)
        count, ttl = pipe.execute()
        if ttl == -1:  # key had no expiry yet (either brand-new, or a race) — set it
            self.redis.expire(key, window_seconds)
        return count <= limit

    def reset(self, key: str) -> None:
        self.redis.delete(key)

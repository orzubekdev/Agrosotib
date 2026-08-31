"""RateLimitService against fakeredis — no real Redis server required."""

from app.services.rate_limit_service import RateLimitService


def test_allows_up_to_the_limit(fake_redis):
    limiter = RateLimitService(fake_redis)
    key = "ratelimit:test:1"

    results = [limiter.hit(key, limit=3, window_seconds=60) for _ in range(3)]
    assert results == [True, True, True]


def test_blocks_once_limit_exceeded(fake_redis):
    limiter = RateLimitService(fake_redis)
    key = "ratelimit:test:2"

    for _ in range(3):
        limiter.hit(key, limit=3, window_seconds=60)

    assert limiter.hit(key, limit=3, window_seconds=60) is False


def test_reset_clears_the_counter(fake_redis):
    limiter = RateLimitService(fake_redis)
    key = "ratelimit:test:3"

    for _ in range(3):
        limiter.hit(key, limit=3, window_seconds=60)
    limiter.reset(key)

    assert limiter.hit(key, limit=3, window_seconds=60) is True


def test_independent_keys_do_not_interfere(fake_redis):
    limiter = RateLimitService(fake_redis)

    for _ in range(3):
        limiter.hit("ratelimit:phone:a", limit=3, window_seconds=60)

    assert limiter.hit("ratelimit:phone:b", limit=3, window_seconds=60) is True

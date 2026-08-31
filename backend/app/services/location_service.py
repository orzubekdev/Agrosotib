"""Driver location ingestion (Phase 8 spec §9-11). Writes go to two places:

- Postgres `driver_locations` (append-only breadcrumb history) and
  `driver_profiles.current_location` (the live fix, GIST-indexed, what the
  matching query reads) — the durable source of truth.
- Redis `driver:location:{driver_id}` — a fast-path cache for "where is this
  driver right now" reads that don't want a Postgres round trip. MVP still
  matches nearby drivers via PostGIS (`DriverProfileRepository.
  find_eligible_nearby`); this key is the seam a future Redis GEO-based
  matching engine would read/write instead (spec §11 — "Architecture
  keyinchalik Redis GEO bilan scale qilishga tayyor bo'lsin").
"""

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import redis
from geoalchemy2.elements import WKTElement

from app.core.config import get_settings
from app.core.exceptions import LocationNotAllowedError, LocationRateLimitError
from app.models.driver import DriverProfile
from app.models.enums import DriverStatus
from app.repositories.driver_repository import DriverLocationRepository, DriverProfileRepository
from app.schemas.delivery import LocationUpdate
from app.services.gps_anomaly_service import GpsAnomalyDetector
from app.services.rate_limit_service import RateLimitService

_REDIS_KEY_PREFIX = "driver:location:"
_REDIS_TTL_SECONDS = 300  # a fix older than this is considered stale for cache reads


@dataclass(frozen=True)
class CachedLocation:
    latitude: float
    longitude: float
    accuracy: float | None
    speed: float | None
    heading: float | None
    updated_at: datetime


class LocationService:
    def __init__(self, db, redis_client: redis.Redis):
        self.db = db
        self.redis = redis_client
        self.rate_limiter = RateLimitService(redis_client)
        self.locations = DriverLocationRepository(db)
        self.drivers = DriverProfileRepository(db)
        self.anomalies = GpsAnomalyDetector(db, get_settings())

    def record(self, driver: DriverProfile, payload: LocationUpdate) -> DriverProfile:
        if driver.status == DriverStatus.OFFLINE:
            raise LocationNotAllowedError("Go AVAILABLE before sending location updates")

        # Configurable floor (Phase 13 spec §77, DRIVER_LOCATION_UPDATE_SECONDS)
        # — was a hardcoded 3s constant through Phase 8.
        min_interval = get_settings().driver_location_update_seconds
        if not self.rate_limiter.hit(
            f"driver_location_rl:{driver.id}", limit=1, window_seconds=min_interval
        ):
            raise LocationRateLimitError(
                f"Location updates are limited to once every {min_interval} seconds"
            )

        previous_fix = self.locations.get_latest_for_driver(driver.id)
        now = datetime.now(UTC)
        self.anomalies.check(
            driver.id,
            previous=previous_fix,
            lat=payload.latitude,
            lng=payload.longitude,
            reported_speed_ms=payload.speed,
            now=now,
        )

        self.locations.record(
            driver.id,
            lat=payload.latitude,
            lng=payload.longitude,
            accuracy=payload.accuracy,
            speed=payload.speed,
            heading=payload.heading,
        )

        driver.current_location = WKTElement(
            f"POINT({payload.longitude} {payload.latitude})", srid=4326
        )
        driver.current_location_updated_at = now
        self.db.commit()

        self._cache_in_redis(driver.id, payload)
        return driver

    def _cache_in_redis(self, driver_id, payload: LocationUpdate) -> None:
        key = f"{_REDIS_KEY_PREFIX}{driver_id}"
        value = json.dumps(
            {
                "lat": payload.latitude,
                "lng": payload.longitude,
                "accuracy": payload.accuracy,
                "speed": payload.speed,
                "heading": payload.heading,
                "updated_at": datetime.now(UTC).isoformat(),
            }
        )
        self.redis.set(key, value, ex=_REDIS_TTL_SECONDS)

    def get_cached_location(self, driver_id: uuid.UUID) -> CachedLocation | None:
        """Buyer live-tracking read path (spec §45) — Redis first, no
        Postgres round trip for a value that's already expected to be
        seconds old anyway."""
        raw = self.redis.get(f"{_REDIS_KEY_PREFIX}{driver_id}")
        if raw is None:
            return None
        data = json.loads(raw)
        return CachedLocation(
            latitude=data["lat"],
            longitude=data["lng"],
            accuracy=data.get("accuracy"),
            speed=data.get("speed"),
            heading=data.get("heading"),
            updated_at=datetime.fromisoformat(data["updated_at"]),
        )

    def cleanup_old_breadcrumbs(self, *, retention_days: int = 30) -> int:
        """location_cleanup_job (spec §59) — prunes `driver_locations` rows
        older than the operationally useful window (docs/database.md §6)."""
        cutoff = datetime.now(UTC) - timedelta(days=retention_days)
        return self.locations.delete_older_than(cutoff)

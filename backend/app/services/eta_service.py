"""ETA recomputation + staleness (Phase 9 spec §21-22). A thin facade over
Phase 8's `RoutingProvider` abstraction — the routing math itself doesn't
change this phase; what's new is treating "no fresh fix" as a first-class
case instead of the caller having to remember the staleness threshold.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import get_settings
from app.services.routing_service import RoutePoint, RoutingProvider, SimpleRoutingProvider


@dataclass(frozen=True)
class EtaResult:
    distance_km: float
    eta_minutes: float
    is_stale: bool


class EtaService:
    def __init__(self, provider: RoutingProvider | None = None):
        self.provider = provider or SimpleRoutingProvider()
        self.settings = get_settings()

    def estimate(
        self,
        *,
        driver_point: RoutePoint,
        destination_point: RoutePoint,
        location_updated_at: datetime,
        now: datetime | None = None,
    ) -> EtaResult:
        now = now or datetime.now(UTC)
        distance_km = self.provider.calculate_distance(driver_point, destination_point)
        eta_minutes = self.provider.calculate_eta(distance_km)
        age_seconds = (now - location_updated_at).total_seconds()
        is_stale = age_seconds > self.settings.location_stale_seconds
        return EtaResult(
            distance_km=round(distance_km, 2), eta_minutes=eta_minutes, is_stale=is_stale
        )

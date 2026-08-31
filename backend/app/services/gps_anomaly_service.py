"""Basic GPS spoofing/anomaly heuristics (spec §79-80) — "AI shart emas":
three cheap checks against the previous breadcrumb, no ML. Called by
LocationService.record() right before the new breadcrumb overwrites the
live fix; a flagged ping is still recorded as normal — this is an
admin-visibility signal only, never an enforcement mechanism (spec §80).

`LocationUpdate.speed` is treated as m/s (the W3C Geolocation / typical
mobile GPS convention) and converted to km/h for the plausibility checks.
"""

import uuid
from datetime import datetime

from app.core.config import Settings
from app.models.driver import DriverLocation
from app.models.enums import GpsAnomalyType
from app.models.gps_anomaly import GpsAnomaly
from app.repositories.gps_anomaly_repository import GpsAnomalyRepository
from app.services.routing_service import RoutePoint, SimpleRoutingProvider

# "Barely moved" thresholds for the FAKE_STATIONARY check — a device
# reporting a real driving speed while its fixes sit within ~20m of each
# other over a normal update interval looks spoofed-to-stationary.
_STATIONARY_JUMP_KM = 0.02
_STATIONARY_REPORTED_SPEED_KMH = 5.0
# Below this distance a jump/speed check is just GPS jitter, not a signal.
_MIN_SIGNAL_DISTANCE_KM = 0.05


class GpsAnomalyDetector:
    def __init__(self, db, settings: Settings):
        self.db = db
        self.settings = settings
        self.anomalies = GpsAnomalyRepository(db)
        self.routing = SimpleRoutingProvider()

    def check(
        self,
        driver_id: uuid.UUID,
        *,
        previous: DriverLocation | None,
        lat: float,
        lng: float,
        reported_speed_ms: float | None,
        now: datetime,
    ) -> None:
        if previous is None:
            return
        elapsed_seconds = (now - previous.recorded_at).total_seconds()
        if elapsed_seconds <= 0:
            return

        distance_km = self.routing.calculate_distance(
            RoutePoint(previous.latitude, previous.longitude), RoutePoint(lat, lng)
        )

        # Checked before the jitter guard below — this is exactly the case
        # where distance stays small while the device claims real motion.
        if reported_speed_ms is not None:
            reported_speed_kmh = reported_speed_ms * 3.6
            if (
                reported_speed_kmh > _STATIONARY_REPORTED_SPEED_KMH
                and distance_km < _STATIONARY_JUMP_KM
            ):
                moved_m = distance_km * 1000
                self._flag(
                    driver_id,
                    GpsAnomalyType.FAKE_STATIONARY,
                    detail_value=reported_speed_kmh,
                    details=f"reported {reported_speed_kmh:.1f}km/h, moved {moved_m:.0f}m",
                )
                return

        if distance_km < _MIN_SIGNAL_DISTANCE_KM:
            return

        if elapsed_seconds < self.settings.gps_min_interval_seconds_for_speed_check:
            # Too short an interval for a reliable speed figure — but a
            # large jump in that window is suspicious on its own.
            if distance_km > 1.0:
                self._flag(
                    driver_id,
                    GpsAnomalyType.LOCATION_JUMP,
                    detail_value=distance_km,
                    details=f"{distance_km:.2f}km in {elapsed_seconds:.1f}s",
                )
            return

        implied_speed_kmh = distance_km / (elapsed_seconds / 3600)
        if implied_speed_kmh > self.settings.gps_max_plausible_speed_kmh:
            self._flag(
                driver_id,
                GpsAnomalyType.IMPOSSIBLE_SPEED,
                detail_value=implied_speed_kmh,
                details=f"{implied_speed_kmh:.1f}km/h implied over {elapsed_seconds:.1f}s",
            )

    def _flag(
        self,
        driver_id: uuid.UUID,
        anomaly_type: GpsAnomalyType,
        *,
        detail_value: float,
        details: str,
    ) -> None:
        self.db.add(
            GpsAnomaly(
                driver_id=driver_id,
                anomaly_type=anomaly_type,
                detail_value=round(detail_value, 2),
                details=details,
            )
        )

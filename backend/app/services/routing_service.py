"""Routing abstraction (Phase 8 spec §47-48). `RoutingProvider` is the seam a
real OSRM/Google Maps/Yandex Maps integration will implement later —
`SimpleRoutingProvider` (haversine distance + a flat average speed) is the
only implementation for now, no external routing API required this phase.

`CachedRoutingProvider` (Phase 16 spec §69) wraps any `RoutingProvider` with
a Redis-backed result cache — a no-op cost saving today since
`SimpleRoutingProvider` is pure in-process math, but the seam a real
network-calling provider will actually need. Not wired into the dispatch
hot path (`driver_matching_service.py`) or `gps_anomaly_service.py`, both
of which want zero Redis round-trip overhead per call; `eta_service.py`'s
existing optional `provider` constructor param is where a caller opts in.
"""

import json
import math
from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings

_EARTH_RADIUS_KM = 6371.0
_CACHE_KEY_PREFIX = "routing:route:"


@dataclass(frozen=True)
class RoutePoint:
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Route:
    distance_km: float
    eta_minutes: float
    points: list[RoutePoint]


class RoutingProvider(Protocol):
    def calculate_distance(self, origin: RoutePoint, destination: RoutePoint) -> float: ...
    def calculate_eta(self, distance_km: float) -> float: ...
    def get_route(self, origin: RoutePoint, destination: RoutePoint) -> Route: ...


class SimpleRoutingProvider:
    """Straight-line (haversine) distance, ETA = distance / average speed.
    No waypoints — `get_route().points` is just [origin, destination]."""

    def __init__(self, average_speed_kmh: float | None = None):
        self.average_speed_kmh = (
            average_speed_kmh
            if average_speed_kmh is not None
            else get_settings().default_average_speed_kmh
        )

    def calculate_distance(self, origin: RoutePoint, destination: RoutePoint) -> float:
        lat1, lng1 = math.radians(origin.latitude), math.radians(origin.longitude)
        lat2, lng2 = math.radians(destination.latitude), math.radians(destination.longitude)
        dlat = lat2 - lat1
        dlng = lng2 - lng1
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
        c = 2 * math.asin(math.sqrt(a))
        return _EARTH_RADIUS_KM * c

    def calculate_eta(self, distance_km: float) -> float:
        if self.average_speed_kmh <= 0:
            return 0.0
        return round((distance_km / self.average_speed_kmh) * 60, 1)

    def get_route(self, origin: RoutePoint, destination: RoutePoint) -> Route:
        distance_km = self.calculate_distance(origin, destination)
        return Route(
            distance_km=round(distance_km, 2),
            eta_minutes=self.calculate_eta(distance_km),
            points=[origin, destination],
        )


class CachedRoutingProvider:
    """Redis-backed cache wrapper for any `RoutingProvider` (spec §69) —
    keyed on origin/destination rounded to 4 decimal places (~11m
    precision), so nearby-identical requests share a cache entry."""

    def __init__(self, inner: RoutingProvider, redis_client, ttl_seconds: int | None = None):
        self.inner = inner
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds or get_settings().routing_cache_ttl_seconds

    def _key(self, origin: RoutePoint, destination: RoutePoint) -> str:
        return (
            f"{_CACHE_KEY_PREFIX}{origin.latitude:.4f},{origin.longitude:.4f}:"
            f"{destination.latitude:.4f},{destination.longitude:.4f}"
        )

    def calculate_distance(self, origin: RoutePoint, destination: RoutePoint) -> float:
        return self.get_route(origin, destination).distance_km

    def calculate_eta(self, distance_km: float) -> float:
        return self.inner.calculate_eta(distance_km)

    def get_route(self, origin: RoutePoint, destination: RoutePoint) -> Route:
        key = self._key(origin, destination)
        cached = self.redis.get(key)
        if cached is not None:
            data = json.loads(cached)
            return Route(
                distance_km=data["distance_km"],
                eta_minutes=data["eta_minutes"],
                points=[RoutePoint(**p) for p in data["points"]],
            )
        route = self.inner.get_route(origin, destination)
        self.redis.set(
            key,
            json.dumps(
                {
                    "distance_km": route.distance_km,
                    "eta_minutes": route.eta_minutes,
                    "points": [
                        {"latitude": p.latitude, "longitude": p.longitude} for p in route.points
                    ],
                }
            ),
            ex=self.ttl_seconds,
        )
        return route

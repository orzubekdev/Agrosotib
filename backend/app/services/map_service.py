"""Map provider abstraction (Phase 9 spec §38-40) — `MapProvider` is the seam
a paid provider (Google/Yandex/Mapbox) could implement later; the only
implementation for now is `OsmMapProvider`, which needs no API key: it just
hands the frontend an OpenStreetMap raster tile URL template plus the
pickup/destination/driver markers to plot on it (actual map rendering is a
frontend concern — Leaflet, per the project's documented tech stack).
"""

import uuid
from dataclasses import dataclass
from typing import Protocol

from app.services.routing_service import RoutePoint


@dataclass(frozen=True)
class MapMarker:
    id: str
    label: str
    latitude: float
    longitude: float
    kind: str  # "pickup" | "destination" | "driver"


@dataclass(frozen=True)
class MapView:
    tile_url_template: str
    attribution: str
    markers: list[MapMarker]


class MapProvider(Protocol):
    def build_view(
        self,
        *,
        pickup: RoutePoint,
        destination: RoutePoint | None,
        driver: RoutePoint | None,
        driver_id: uuid.UUID | None = None,
    ) -> MapView: ...


class OsmMapProvider:
    """OpenStreetMap standard raster tiles — no API key, fine for
    development/low-volume use; a production deployment should swap in a
    paid tile provider (same `MapProvider` interface) to respect OSM's usage
    policy at scale."""

    _TILE_URL_TEMPLATE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    _ATTRIBUTION = "© OpenStreetMap contributors"

    def build_view(
        self,
        *,
        pickup: RoutePoint,
        destination: RoutePoint | None,
        driver: RoutePoint | None,
        driver_id: uuid.UUID | None = None,
    ) -> MapView:
        markers = [
            MapMarker(
                id="pickup",
                label="Olib ketish",
                latitude=pickup.latitude,
                longitude=pickup.longitude,
                kind="pickup",
            )
        ]
        if destination is not None:
            markers.append(
                MapMarker(
                    id="destination",
                    label="Yetkazish",
                    latitude=destination.latitude,
                    longitude=destination.longitude,
                    kind="destination",
                )
            )
        if driver is not None:
            markers.append(
                MapMarker(
                    id=f"driver-{driver_id}" if driver_id else "driver",
                    label="Haydovchi",
                    latitude=driver.latitude,
                    longitude=driver.longitude,
                    kind="driver",
                )
            )
        return MapView(
            tile_url_template=self._TILE_URL_TEMPLATE,
            attribution=self._ATTRIBUTION,
            markers=markers,
        )

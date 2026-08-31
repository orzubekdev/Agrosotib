"""Pure logic — no DB needed. MapProvider marker construction (Phase 9 spec
§38-40)."""

import uuid

from app.services.map_service import OsmMapProvider
from app.services.routing_service import RoutePoint


def test_build_view_includes_pickup_marker_only_by_default():
    provider = OsmMapProvider()
    view = provider.build_view(pickup=RoutePoint(41.31, 69.24), destination=None, driver=None)
    kinds = [m.kind for m in view.markers]
    assert kinds == ["pickup"]
    assert view.tile_url_template
    assert view.attribution


def test_build_view_includes_all_three_markers():
    provider = OsmMapProvider()
    driver_id = uuid.uuid4()
    view = provider.build_view(
        pickup=RoutePoint(41.31, 69.24),
        destination=RoutePoint(41.35, 69.30),
        driver=RoutePoint(41.32, 69.25),
        driver_id=driver_id,
    )
    kinds = {m.kind for m in view.markers}
    assert kinds == {"pickup", "destination", "driver"}
    driver_marker = next(m for m in view.markers if m.kind == "driver")
    assert str(driver_id) in driver_marker.id

"""Pure logic — no DB needed. Haversine distance + ETA (Phase 8 spec §47-48,
test #27 delivery fee indirectly depends on this)."""

from app.services.routing_service import RoutePoint, SimpleRoutingProvider


def test_distance_between_identical_points_is_zero():
    provider = SimpleRoutingProvider()
    point = RoutePoint(41.311081, 69.240562)
    assert provider.calculate_distance(point, point) == 0.0


def test_distance_tashkent_to_samarkand_is_roughly_correct():
    # Known great-circle distance ~ 260km between these two city centers.
    provider = SimpleRoutingProvider()
    tashkent = RoutePoint(41.2995, 69.2401)
    samarkand = RoutePoint(39.6270, 66.9750)
    distance = provider.calculate_distance(tashkent, samarkand)
    assert 250 < distance < 270


def test_eta_uses_configured_average_speed():
    provider = SimpleRoutingProvider(average_speed_kmh=60)
    assert provider.calculate_eta(60) == 60.0  # 60km at 60km/h = 1 hour = 60 minutes
    assert provider.calculate_eta(30) == 30.0


def test_eta_zero_speed_does_not_divide_by_zero():
    provider = SimpleRoutingProvider(average_speed_kmh=0)
    assert provider.calculate_eta(100) == 0.0


def test_get_route_returns_origin_and_destination_as_points():
    provider = SimpleRoutingProvider(average_speed_kmh=30)
    origin = RoutePoint(41.31, 69.24)
    destination = RoutePoint(41.35, 69.30)
    route = provider.get_route(origin, destination)
    assert route.points == [origin, destination]
    assert route.distance_km > 0
    assert route.eta_minutes > 0

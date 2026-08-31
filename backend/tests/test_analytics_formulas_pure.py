"""Pure logic — no DB needed. The percentage/rate helper underlying every
analytics endpoint's conversion-rate and cancellation-rate fields (spec
§35, §38-39)."""

from app.services.analytics_service import AnalyticsService, _rate


def test_rate_basic_percentage():
    assert _rate(25, 100) == 25.0
    assert _rate(1, 3) == 33.33


def test_rate_zero_denominator_returns_zero_not_a_crash():
    assert _rate(5, 0) == 0.0


def test_rate_full_conversion():
    assert _rate(10, 10) == 100.0


def test_driver_utilization_caps_at_100_percent():
    """Spec §39: active delivery time / available time — a repository
    reporting more "active" seconds than the window theoretically allows
    (e.g. overlapping assignments counted independently) must never surface
    as over 100%."""

    class _StubRepo:
        def total_active_delivery_seconds(self, date_from, date_to):
            return 999_999_999.0  # deliberately absurd — more than any window

    service = AnalyticsService.__new__(AnalyticsService)
    service.repo = _StubRepo()

    import datetime as _dt

    today = _dt.date(2026, 1, 1)
    result = service._driver_utilization(today, today, online_drivers=1)
    assert result == 100.0


def test_driver_utilization_is_none_with_no_online_drivers():
    service = AnalyticsService.__new__(AnalyticsService)
    import datetime as _dt

    today = _dt.date(2026, 1, 1)
    assert service._driver_utilization(today, today, online_drivers=0) is None

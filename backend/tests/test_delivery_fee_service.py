"""Pure logic — no DB needed. Delivery fee formula (Phase 7 spec §10, test #26)."""

from decimal import Decimal

from app.models.enums import VehicleType
from app.services.delivery_fee_service import DeliveryFeeService


def test_base_formula_matches_business_logic_doc_example():
    # docs/business-logic.md §5's worked example, adapted to this service's
    # default settings (base 30000, price_per_km 2500, price_per_kg 100).
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=200, cargo_weight_kg=1000)

    assert breakdown.base_price == Decimal("30000.00")
    assert breakdown.distance_price == Decimal("500000.00")
    assert breakdown.weight_price == Decimal("100000.00")
    assert breakdown.vehicle_fee == Decimal("0.00")
    assert breakdown.urgency_fee == Decimal("0.00")
    assert breakdown.total_price == Decimal("630000.00")


def test_non_car_vehicle_adds_vehicle_fee():
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=10, cargo_weight_kg=50, vehicle_type=VehicleType.VAN)
    assert breakdown.vehicle_fee == Decimal("100000.00")


def test_car_vehicle_has_no_surcharge():
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=10, cargo_weight_kg=50, vehicle_type=VehicleType.CAR)
    assert breakdown.vehicle_fee == Decimal("0.00")


def test_urgent_adds_urgency_fee():
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=10, cargo_weight_kg=50, urgent=True)
    assert breakdown.urgency_fee == Decimal("30000.00")


def test_zero_distance_and_weight_is_just_base_price():
    service = DeliveryFeeService()
    breakdown = service.calculate(distance_km=0, cargo_weight_kg=0)
    assert breakdown.total_price == breakdown.base_price

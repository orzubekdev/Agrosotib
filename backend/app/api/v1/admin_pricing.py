"""Admin pricing management (Phase 16 spec §99-102) — PricingRule/SurgeRule
CRUD plus a price simulator and a dispatch simulator, gated by the
`pricing.manage` permission.
"""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_driver_logistics_enabled, require_permission
from app.models.user import User
from app.schemas.pricing import (
    DispatchSimulateCandidate,
    DispatchSimulateRequest,
    PriceSimulateRequest,
    PriceSimulateResponse,
    PricingRuleCreate,
    PricingRuleRead,
    PricingRuleUpdate,
    SurgeRuleCreate,
    SurgeRuleRead,
    SurgeRuleUpdate,
)
from app.services.admin_pricing_service import AdminPricingService
from app.services.driver_matching_service import DriverMatchingService

router = APIRouter(prefix="/admin/pricing", tags=["admin"])

_require_pricing = require_permission("pricing.manage")


def get_pricing_service(db: Session = Depends(get_db)) -> AdminPricingService:
    return AdminPricingService(db)


def get_matching_service(db: Session = Depends(get_db)) -> DriverMatchingService:
    return DriverMatchingService(db)


# -- pricing rules ------------------------------------------------------------


@router.get("/rules", response_model=list[PricingRuleRead], summary="List pricing rules")
def list_pricing_rules(
    _admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> list[PricingRuleRead]:
    return [PricingRuleRead.model_validate(r) for r in service.list_pricing_rules()]


@router.post("/rules", response_model=PricingRuleRead, summary="Create a pricing rule")
def create_pricing_rule(
    payload: PricingRuleCreate,
    admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> PricingRuleRead:
    rule = service.create_pricing_rule(admin, **payload.model_dump())
    return PricingRuleRead.model_validate(rule)


@router.patch(
    "/rules/{rule_id}",
    response_model=PricingRuleRead,
    summary="Update a pricing rule",
    responses={404: {"description": "PRICING_RULE_NOT_FOUND"}},
)
def update_pricing_rule(
    rule_id: uuid.UUID,
    payload: PricingRuleUpdate,
    admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> PricingRuleRead:
    rule = service.update_pricing_rule(admin, rule_id, **payload.model_dump(exclude_unset=True))
    return PricingRuleRead.model_validate(rule)


@router.delete(
    "/rules/{rule_id}",
    status_code=204,
    summary="Delete a pricing rule",
    responses={404: {"description": "PRICING_RULE_NOT_FOUND"}},
)
def delete_pricing_rule(
    rule_id: uuid.UUID,
    admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> None:
    service.delete_pricing_rule(admin, rule_id)


# -- surge rules ------------------------------------------------------------


@router.get("/surge-rules", response_model=list[SurgeRuleRead], summary="List surge pricing rules")
def list_surge_rules(
    _admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> list[SurgeRuleRead]:
    return [SurgeRuleRead.model_validate(r) for r in service.list_surge_rules()]


@router.post("/surge-rules", response_model=SurgeRuleRead, summary="Create a surge rule")
def create_surge_rule(
    payload: SurgeRuleCreate,
    admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> SurgeRuleRead:
    rule = service.create_surge_rule(admin, **payload.model_dump())
    return SurgeRuleRead.model_validate(rule)


@router.patch(
    "/surge-rules/{rule_id}",
    response_model=SurgeRuleRead,
    summary="Update a surge rule",
    responses={404: {"description": "SURGE_RULE_NOT_FOUND"}},
)
def update_surge_rule(
    rule_id: uuid.UUID,
    payload: SurgeRuleUpdate,
    admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> SurgeRuleRead:
    rule = service.update_surge_rule(admin, rule_id, **payload.model_dump(exclude_unset=True))
    return SurgeRuleRead.model_validate(rule)


@router.delete(
    "/surge-rules/{rule_id}",
    status_code=204,
    summary="Delete a surge rule",
    responses={404: {"description": "SURGE_RULE_NOT_FOUND"}},
)
def delete_surge_rule(
    rule_id: uuid.UUID,
    admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> None:
    service.delete_surge_rule(admin, rule_id)


# -- simulators ------------------------------------------------------------


@router.post(
    "/simulate", response_model=PriceSimulateResponse, summary="Price simulator (spec §99-101)"
)
def simulate_price(
    payload: PriceSimulateRequest,
    _admin: User = Depends(_require_pricing),
    service: AdminPricingService = Depends(get_pricing_service),
) -> PriceSimulateResponse:
    breakdown = service.simulate_price(
        distance_km=payload.distance_km,
        cargo_weight_kg=payload.cargo_weight_kg,
        vehicle_type=payload.vehicle_type,
        urgent=payload.urgent,
        on_date=payload.on_date,
    )
    return PriceSimulateResponse(
        base_price=float(breakdown.base_price),
        distance_price=float(breakdown.distance_price),
        weight_price=float(breakdown.weight_price),
        vehicle_fee=float(breakdown.vehicle_fee),
        urgency_fee=float(breakdown.urgency_fee),
        time_fee=float(breakdown.time_fee),
        demand_fee=float(breakdown.demand_fee),
        discount=float(breakdown.discount),
        total_price=float(breakdown.total_price),
        surge_multiplier=breakdown.surge_multiplier,
    )


@router.post(
    "/simulate-dispatch",
    response_model=list[DispatchSimulateCandidate],
    summary="Dispatch simulator (spec §99-102)",
    # Phase 25: reads live driver rows, unlike the price-only simulator above.
    dependencies=[Depends(require_driver_logistics_enabled)],
)
def simulate_dispatch(
    payload: DispatchSimulateRequest,
    _admin: User = Depends(_require_pricing),
    service: DriverMatchingService = Depends(get_matching_service),
) -> list[DispatchSimulateCandidate]:
    results = service.simulate(
        pickup_lat=payload.pickup_lat,
        pickup_lng=payload.pickup_lng,
        cargo_weight_kg=payload.cargo_weight_kg,
        vehicle_type_required=payload.vehicle_type_required,
    )
    return [DispatchSimulateCandidate(**r) for r in results]

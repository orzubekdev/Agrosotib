"""Fraud/risk scoring — admin surface (Phase 19 spec §67, §117)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.enums import RiskEntityType, RiskLevel
from app.models.user import User
from app.repositories.risk_score_repository import RiskScoreRepository
from app.schemas.pagination import Page
from app.schemas.risk import RiskScoreRead
from app.services.risk_scoring_service import RiskScoringService

router = APIRouter(prefix="/admin/risk", tags=["admin"])

_require_read = require_permission("risk.read")
_require_manage = require_permission("risk.manage")


def get_risk_service(db: Session = Depends(get_db)) -> RiskScoringService:
    return RiskScoringService(db)


@router.get("/users", response_model=Page[RiskScoreRead], summary="User risk scores")
def list_user_risk_scores(
    level: RiskLevel | None = None,
    min_score: int | None = Query(None, ge=0, le=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[RiskScoreRead]:
    items, total = RiskScoreRepository(db).list_paginated(
        entity_type=RiskEntityType.USER,
        level=level,
        min_score=min_score,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [RiskScoreRead.model_validate(i) for i in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/orders", response_model=Page[RiskScoreRead], summary="Order risk scores")
def list_order_risk_scores(
    level: RiskLevel | None = None,
    min_score: int | None = Query(None, ge=0, le=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[RiskScoreRead]:
    items, total = RiskScoreRepository(db).list_paginated(
        entity_type=RiskEntityType.ORDER,
        level=level,
        min_score=min_score,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [RiskScoreRead.model_validate(i) for i in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/users/{user_id}/recompute",
    response_model=RiskScoreRead,
    summary="Recompute a user's risk score now",
)
def recompute_user_risk(
    user_id: uuid.UUID,
    _admin: User = Depends(_require_manage),
    service: RiskScoringService = Depends(get_risk_service),
) -> RiskScoreRead:
    return RiskScoreRead.model_validate(service.score_user(user_id))


@router.post(
    "/orders/{order_id}/recompute",
    response_model=RiskScoreRead,
    summary="Recompute an order's risk score now",
    responses={404: {"description": "RISK_SCORE_NOT_FOUND — order not found"}},
)
def recompute_order_risk(
    order_id: uuid.UUID,
    _admin: User = Depends(_require_manage),
    service: RiskScoringService = Depends(get_risk_service),
) -> RiskScoreRead:
    return RiskScoreRead.model_validate(service.score_order(order_id))

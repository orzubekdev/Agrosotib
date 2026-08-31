"""Analytics anomaly alerts — rule CRUD + fired-alert history (spec §61-64)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.user import User
from app.schemas.analytics_alert import AlertRuleCreate, AlertRuleRead, AnalyticsAlertRead
from app.schemas.pagination import Page
from app.services.analytics_alert_service import AnalyticsAlertService

router = APIRouter(prefix="/admin/alerts", tags=["admin"])

_require_alerts = require_permission("analytics.alerts")


def get_alert_service(db: Session = Depends(get_db)) -> AnalyticsAlertService:
    return AnalyticsAlertService(db)


@router.get("/rules", response_model=list[AlertRuleRead], summary="List alert rules")
def list_rules(
    _admin: User = Depends(_require_alerts),
    service: AnalyticsAlertService = Depends(get_alert_service),
) -> list[AlertRuleRead]:
    return [AlertRuleRead.model_validate(r) for r in service.list_rules()]


@router.post(
    "/rules", response_model=AlertRuleRead, status_code=201, summary="Create an alert rule"
)
def create_rule(
    payload: AlertRuleCreate,
    _admin: User = Depends(_require_alerts),
    service: AnalyticsAlertService = Depends(get_alert_service),
) -> AlertRuleRead:
    rule = service.create_rule(
        metric=payload.metric,
        operator=payload.operator,
        threshold=payload.threshold,
        severity=payload.severity,
    )
    return AlertRuleRead.model_validate(rule)


@router.patch(
    "/rules/{rule_id}",
    response_model=AlertRuleRead,
    summary="Enable/disable an alert rule",
    responses={404: {"description": "ALERT_RULE_NOT_FOUND"}},
)
def set_rule_enabled(
    rule_id: uuid.UUID,
    enabled: bool,
    _admin: User = Depends(_require_alerts),
    service: AnalyticsAlertService = Depends(get_alert_service),
) -> AlertRuleRead:
    rule = service.set_enabled(rule_id, enabled)
    return AlertRuleRead.model_validate(rule)


@router.get("", response_model=Page[AnalyticsAlertRead], summary="Fired alert history")
def list_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_alerts),
    service: AnalyticsAlertService = Depends(get_alert_service),
) -> Page[AnalyticsAlertRead]:
    items, total = service.list_alerts(page=page, page_size=page_size)
    return Page.of(
        [AnalyticsAlertRead.model_validate(a) for a in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/{alert_id}/acknowledge",
    response_model=AnalyticsAlertRead,
    summary="Acknowledge a fired alert",
    responses={404: {"description": "ALERT_RULE_NOT_FOUND"}},
)
def acknowledge(
    alert_id: uuid.UUID,
    admin: User = Depends(_require_alerts),
    service: AnalyticsAlertService = Depends(get_alert_service),
) -> AnalyticsAlertRead:
    alert = service.acknowledge(alert_id, admin.id)
    return AnalyticsAlertRead.model_validate(alert)

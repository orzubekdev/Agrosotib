import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import AlertOperator, AlertSeverity


class AlertRuleCreate(BaseModel):
    metric: str
    operator: AlertOperator
    threshold: float
    severity: AlertSeverity = AlertSeverity.WARNING


class AlertRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    metric: str
    operator: AlertOperator
    threshold: float
    severity: AlertSeverity
    enabled: bool
    created_at: datetime


class AnalyticsAlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: uuid.UUID
    metric: str
    value: float
    threshold: float
    severity: AlertSeverity
    message: str
    acknowledged_at: datetime | None
    created_at: datetime

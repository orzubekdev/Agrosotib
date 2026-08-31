"""Anomaly alerting (spec §61-64). `AnalyticsAlertRule` is the config
(threshold + operator per metric); `AnalyticsAlert` is one fired instance,
created when `analytics_alert_worker` evaluates a rule and finds it
triggered — kept as its own table (not just a notification) so the admin
alert dashboard (spec §64) has a real history to list/filter, independent of
whatever channel the accompanying `Notification` row went out on."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import AlertOperator, AlertSeverity


class AnalyticsAlertRule(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "analytics_alert_rules"

    # Free-text metric key (e.g. "no_driver_rate", "payment_failure_rate",
    # "cancellation_rate") resolved by `AnalyticsAlertService._METRICS`, a
    # fixed dict of metric_key -> callable — not an enum, since the metric
    # catalogue is expected to grow without a migration each time (mirrors
    # `OutboxEvent.event_type`'s free-string precedent, Phase 9).
    metric: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    operator: Mapped[AlertOperator] = mapped_column(
        Enum(AlertOperator, name="alert_operator"), nullable=False
    )
    threshold: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity, name="alert_severity"), nullable=False, default=AlertSeverity.WARNING
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class AnalyticsAlert(UUIDMixin, Base):
    __tablename__ = "analytics_alerts"

    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analytics_alert_rules.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    threshold: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity, name="alert_severity"), nullable=False
    )
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Despite the name, this follows the established `AdminAction.
    # admin_user_id` convention (Phase 11) and references `users.id`, not
    # `admin_users.id` — `require_permission()` dependencies resolve to a
    # `User`, never an `AdminUser`, so every other admin-audit FK in this
    # codebase points at the unified users table too.
    acknowledged_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

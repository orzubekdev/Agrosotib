"""Anomaly alerting (spec §61-64). `_METRICS` is a fixed dict of metric_key
-> a callable computing that metric's current value over a rolling 24-hour
window — not an enum, since the metric catalogue is expected to grow without
a migration each time it does (mirrors `OutboxEvent.event_type`'s free-string
precedent). `evaluate()` is called by `analytics_alert_worker` on every tick;
a rule that's still within `alert_recheck_cooldown_minutes` of its last fire
is skipped so one ongoing anomaly doesn't spam a new alert every tick."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AlertRuleNotFoundError
from app.models.analytics_alert import AnalyticsAlert, AnalyticsAlertRule
from app.models.enums import (
    AlertOperator,
    AlertSeverity,
    NotificationType,
    RiskLevel,
    UserRole,
)
from app.models.financial_daily_metric import FinancialDailyMetric
from app.repositories.analytics_alert_repository import (
    AnalyticsAlertRepository,
    AnalyticsAlertRuleRepository,
)
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.background_job_repository import BackgroundJobRepository
from app.repositories.risk_score_repository import RiskScoreRepository
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService


def _rate(numerator: float, denominator: float) -> float | None:
    return round(numerator / denominator * 100, 2) if denominator else None


class _MetricContext:
    def __init__(
        self, repo: AnalyticsRepository, date_from: date, date_to: date, db: Session | None = None
    ):
        self.repo = repo
        self.date_from = date_from
        self.date_to = date_to
        self.db = db

    def no_driver_rate(self) -> float | None:
        outcomes = self.repo.delivery_outcome_counts(self.date_from, self.date_to)
        total = sum(outcomes.values())
        failed = self.repo.no_driver_count(self.date_from, self.date_to)
        return _rate(failed, total)

    def payment_failure_rate(self) -> float | None:
        counts = self.repo.payment_attempt_counts(self.date_from, self.date_to)
        total = sum(counts.values())
        failed = counts.get("FAILED", 0)
        return _rate(failed, total)

    def cancellation_rate(self) -> float | None:
        daily = self.repo.daily_order_stats(self.date_from, self.date_to)
        total = sum(v["orders"] for v in daily.values())
        cancelled = sum(v["cancelled"] for v in daily.values())
        return _rate(cancelled, total)

    def revenue_change_percent(self) -> float | None:
        from app.services.analytics_service import AnalyticsService

        prev_from, prev_to = AnalyticsService.previous_period(self.date_from, self.date_to)
        current = float(self.repo.platform_revenue(self.date_from, self.date_to))
        previous = float(self.repo.platform_revenue(prev_from, prev_to))
        if previous == 0:
            return None
        return round((current - previous) / previous * 100, 2)

    def delivery_time_change_percent(self) -> float | None:
        from app.services.analytics_service import AnalyticsService

        prev_from, prev_to = AnalyticsService.previous_period(self.date_from, self.date_to)
        current = self.repo.average_delivery_seconds(self.date_from, self.date_to)
        previous = self.repo.average_delivery_seconds(prev_from, prev_to)
        if not current or not previous:
            return None
        return round((current - previous) / previous * 100, 2)

    # -- Phase 19 (spec §89) — fraud/ledger/queue signals, none of which
    # existed before this phase's RiskScore/queue-depth infrastructure. ----

    def fraud_spike(self) -> float | None:
        """Count of entities newly scored HIGH or CRITICAL in the window
        (spec §71/§89) — a raw count, not a rate: risk scoring is on-demand
        (`RiskScoringService`), so there's no fixed denominator of "total
        entities scored" the way payment/cancellation rates have one."""
        if self.db is None:
            return None
        since = datetime.combine(self.date_from, datetime.min.time(), tzinfo=UTC)
        repo = RiskScoreRepository(self.db)
        high = repo.count_by_level_since(RiskLevel.HIGH, since=since)
        critical = repo.count_by_level_since(RiskLevel.CRITICAL, since=since)
        return float(high + critical)

    def ledger_mismatch(self) -> float | None:
        """Yesterday's `FinancialDailyMetric.reconciliation_diff` — already
        computed daily by `jobs.financial_reconciliation` (Phase 15); this
        just exposes it to the same threshold/severity rule engine every
        other metric uses instead of only its own dedicated alert path."""
        if self.db is None:
            return None
        row = self.db.get(FinancialDailyMetric, self.date_from)
        return float(row.reconciliation_diff) if row is not None else None

    def queue_failure(self) -> float | None:
        """Total currently-FAILED background jobs (spec §89's queue-failure
        signal) — an absolute count, not windowed, since a stuck failed job
        stays a live problem until someone retries or resolves it."""
        if self.db is None:
            return None
        return float(BackgroundJobRepository(self.db).count_failed())


_METRICS: dict[str, Callable[[_MetricContext], float | None]] = {
    "no_driver_rate": _MetricContext.no_driver_rate,
    "payment_failure_rate": _MetricContext.payment_failure_rate,
    "cancellation_rate": _MetricContext.cancellation_rate,
    "revenue_change_percent": _MetricContext.revenue_change_percent,
    "delivery_time_change_percent": _MetricContext.delivery_time_change_percent,
    "fraud_spike": _MetricContext.fraud_spike,
    "ledger_mismatch": _MetricContext.ledger_mismatch,
    "queue_failure": _MetricContext.queue_failure,
}

_OPERATORS: dict[AlertOperator, Callable[[float, float], bool]] = {
    AlertOperator.GT: lambda v, t: v > t,
    AlertOperator.LT: lambda v, t: v < t,
    AlertOperator.GTE: lambda v, t: v >= t,
    AlertOperator.LTE: lambda v, t: v <= t,
    AlertOperator.EQ: lambda v, t: v == t,
}


class AnalyticsAlertService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.rules = AnalyticsAlertRuleRepository(db)
        self.alerts = AnalyticsAlertRepository(db)
        self.analytics_repo = AnalyticsRepository(db)
        self.users = UserRepository(db)
        self.notifications = NotificationService(db)

    # -- rule CRUD (admin, spec §62) ----------------------------------------

    def list_rules(self) -> list[AnalyticsAlertRule]:
        return self.rules.list_all()

    def create_rule(
        self, *, metric: str, operator: AlertOperator, threshold: float, severity: AlertSeverity
    ) -> AnalyticsAlertRule:
        rule = AnalyticsAlertRule(
            metric=metric, operator=operator, threshold=threshold, severity=severity
        )
        self.rules.create(rule)
        self.db.commit()
        return rule

    def set_enabled(self, rule_id, enabled: bool) -> AnalyticsAlertRule:
        rule = self.rules.get(rule_id)
        if rule is None:
            raise AlertRuleNotFoundError("Alert rule not found")
        rule.enabled = enabled
        self.db.commit()
        return rule

    def list_alerts(self, *, page: int = 1, page_size: int = 20):
        return self.alerts.list_paginated(page=page, page_size=page_size)

    def acknowledge(self, alert_id, admin_user_id) -> AnalyticsAlert:
        alert = self.alerts.get(alert_id)
        if alert is None:
            raise AlertRuleNotFoundError("Alert not found")
        alert.acknowledged_at = datetime.now(UTC)
        alert.acknowledged_by_admin_id = admin_user_id
        self.db.commit()
        return alert

    # -- evaluation (worker, spec §61) --------------------------------------

    def evaluate_all(self) -> list[AnalyticsAlert]:
        """Evaluates every enabled rule over a rolling 24h window, fires an
        `AnalyticsAlert` + notifies every active admin for anything
        triggered and not still within cooldown. Returns the alerts newly
        created this run."""
        today = date.today()
        yesterday = today - timedelta(days=1)
        ctx = _MetricContext(self.analytics_repo, yesterday, today, db=self.db)
        fired: list[AnalyticsAlert] = []

        for rule in self.rules.list_enabled():
            metric_fn = _METRICS.get(rule.metric)
            if metric_fn is None:
                continue
            value = metric_fn(ctx)
            if value is None:
                continue
            comparator = _OPERATORS[rule.operator]
            if not comparator(value, float(rule.threshold)):
                continue
            if self.alerts.recently_fired(
                rule.id, cooldown_minutes=self.settings.alert_recheck_cooldown_minutes
            ):
                continue

            alert = AnalyticsAlert(
                rule_id=rule.id,
                metric=rule.metric,
                value=value,
                threshold=rule.threshold,
                severity=rule.severity,
                message=(
                    f"{rule.metric} = {value} ({rule.operator.value} {rule.threshold} threshold)"
                ),
            )
            self.db.add(alert)
            self.db.flush()
            fired.append(alert)
            self._notify_admins(alert)

        if fired:
            self.db.commit()
        return fired

    def _notify_admins(self, alert: AnalyticsAlert) -> None:
        for admin in self.users.list_active_by_role(UserRole.ADMIN):
            self.notifications.create(
                admin.id,
                NotificationType.SYSTEM_ALERT,
                f"Analytics alert: {alert.metric}",
                alert.message,
            )

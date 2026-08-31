"""analytics_bi_engine

Revision ID: b0d2f4a6c8e1
Revises: a8c0e2f4b6d8
Create Date: 2026-08-29 00:00:00

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b0d2f4a6c8e1"
down_revision: str | None = "a8c0e2f4b6d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ANALYTICS_EVENT_TYPE_VALUES = [
    "USER_REGISTERED",
    "USER_LOGIN",
    "USER_VERIFIED",
    "FARMER_REGISTERED",
    "DRIVER_REGISTERED",
    "DRIVER_ONLINE",
    "DRIVER_OFFLINE",
    "PRODUCT_CREATED",
    "PRODUCT_VIEWED",
    "PRODUCT_UPDATED",
    "ORDER_CREATED",
    "ORDER_CONFIRMED",
    "ORDER_CANCELLED",
    "ORDER_COMPLETED",
    "DELIVERY_CREATED",
    "DRIVER_OFFER_SENT",
    "DRIVER_OFFER_ACCEPTED",
    "DRIVER_OFFER_REJECTED",
    "DRIVER_ASSIGNED",
    "PICKUP_COMPLETED",
    "DELIVERY_COMPLETED",
    "PAYMENT_SUCCESS",
    "PAYMENT_FAILED",
    "REFUND_CREATED",
    "REFUND_COMPLETED",
]
ANALYTICS_ACTOR_TYPE_VALUES = ["BUYER", "FARMER", "DRIVER", "ADMIN", "SYSTEM"]
ANALYTICS_ENTITY_TYPE_VALUES = [
    "USER",
    "FARMER",
    "DRIVER",
    "PRODUCT",
    "ORDER",
    "DELIVERY",
    "DRIVER_OFFER",
    "PAYMENT",
    "REFUND",
]
ALERT_OPERATOR_VALUES = ["GT", "LT", "GTE", "LTE", "EQ"]
ALERT_SEVERITY_VALUES = ["INFO", "WARNING", "CRITICAL"]
REPORT_FREQUENCY_VALUES = ["DAILY", "WEEKLY", "MONTHLY"]

EXPORT_FORMAT_VALUES_BEFORE = ["CSV", "XLSX"]
EXPORT_FORMAT_VALUES_CURRENT = [*EXPORT_FORMAT_VALUES_BEFORE, "PDF"]

# Uzbekistan's 14 administrative regions + one sentinel "unmatched" bucket
# (spec §26 — "Database region-based architecture bilan ishlasin"). Fixed
# ids generated once here so seed rows are stable across environments; the
# RegionResolver aliases below are lowercased substrings matched against
# Address.city/district at address-creation time (see app/services/
# region_resolver.py) — a pragmatic text heuristic, not real geocoding.
REGION_SEED = [
    ("Toshkent shahri", "TSH", "toshkent shahri,tashkent city,toshkent sh"),
    ("Toshkent viloyati", "TSHV", "toshkent viloyati,tashkent region,toshkent v"),
    ("Andijon", "AND", "andijon,andijan"),
    ("Buxoro", "BUX", "buxoro,bukhara"),
    ("Farg'ona", "FAR", "fargona,farg'ona,fergana"),
    ("Jizzax", "JIZ", "jizzax,jizzakh"),
    ("Namangan", "NAM", "namangan"),
    ("Navoiy", "NAV", "navoiy,navoi"),
    ("Qashqadaryo", "QAS", "qashqadaryo,qarshi,kashkadarya"),
    ("Qoraqalpog'iston", "QOR", "qoraqalpogiston,qoraqalpog'iston,karakalpakstan,nukus"),
    ("Samarqand", "SAM", "samarqand,samarkand"),
    ("Sirdaryo", "SIR", "sirdaryo,sirdarya,guliston"),
    ("Surxondaryo", "SUR", "surxondaryo,surkhandarya,termiz"),
    ("Xorazm", "XOR", "xorazm,khorezm,urganch"),
    ("Noma'lum", "UNK", ""),
]

METRICS_DICTIONARY_SEED = [
    (
        "gmv",
        "Gross Merchandise Value — total value of completed orders",
        "SUM(orders.total_amount) WHERE orders.status = COMPLETED",
        "orders table (order-derived)",
        "analytics",
    ),
    (
        "platform_revenue",
        "Platform's own earnings — commission + delivery commission + service fees",
        "SUM(financial_transactions.amount) WHERE type = PLATFORM_COMMISSION",
        "financial_transactions (ledger-derived)",
        "finance",
    ),
    (
        "average_order_value",
        "Average value of a completed order",
        "gmv / completed_orders",
        "orders table",
        "analytics",
    ),
    (
        "order_success_rate",
        "Share of orders that reached COMPLETED",
        "completed_orders / total_orders",
        "orders table",
        "analytics",
    ),
    (
        "cancellation_rate",
        "Share of orders that ended CANCELLED",
        "cancelled_orders / total_orders",
        "orders table",
        "analytics",
    ),
    (
        "driver_earning",
        "A driver's own payout share of completed deliveries",
        "SUM(financial_transactions.amount) WHERE type = DRIVER_EARNING AND to_account = driver",
        "financial_transactions / wallets (ledger-derived)",
        "finance",
    ),
    (
        "repeat_purchase_rate",
        "Share of buyers with >=1 completed order who have >1",
        "buyers_with_gt1_completed_order / buyers_with_gte1_completed_order",
        "orders table",
        "analytics",
    ),
]


def upgrade() -> None:
    bind = op.get_bind()

    for value in ["PDF"]:
        op.execute(f"ALTER TYPE export_format ADD VALUE IF NOT EXISTS '{value}'")

    analytics_event_type = postgresql.ENUM(
        *ANALYTICS_EVENT_TYPE_VALUES, name="analytics_event_type"
    )
    analytics_event_type.create(bind, checkfirst=True)
    analytics_actor_type = postgresql.ENUM(
        *ANALYTICS_ACTOR_TYPE_VALUES, name="analytics_actor_type"
    )
    analytics_actor_type.create(bind, checkfirst=True)
    analytics_entity_type = postgresql.ENUM(
        *ANALYTICS_ENTITY_TYPE_VALUES, name="analytics_entity_type"
    )
    analytics_entity_type.create(bind, checkfirst=True)
    alert_operator = postgresql.ENUM(*ALERT_OPERATOR_VALUES, name="alert_operator")
    alert_operator.create(bind, checkfirst=True)
    alert_severity = postgresql.ENUM(*ALERT_SEVERITY_VALUES, name="alert_severity")
    alert_severity.create(bind, checkfirst=True)
    report_frequency = postgresql.ENUM(*REPORT_FREQUENCY_VALUES, name="report_frequency")
    report_frequency.create(bind, checkfirst=True)

    # --- regions -------------------------------------------------------
    op.create_table(
        "regions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("code", sa.String(10), nullable=False),
        sa.Column("aliases", sa.String(500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("name", name="uq_regions_name"),
        sa.UniqueConstraint("code", name="uq_regions_code"),
    )

    op.add_column("addresses", sa.Column("region_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_addresses_region_id_regions",
        "addresses",
        "regions",
        ["region_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_addresses_region_id", "addresses", ["region_id"])

    # --- analytics_events ------------------------------------------------
    op.create_table(
        "analytics_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_id", sa.String(64), nullable=False),
        sa.Column(
            "event_type",
            postgresql.ENUM(
                *ANALYTICS_EVENT_TYPE_VALUES, name="analytics_event_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_type",
            postgresql.ENUM(
                *ANALYTICS_ACTOR_TYPE_VALUES, name="analytics_actor_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column(
            "entity_type",
            postgresql.ENUM(
                *ANALYTICS_ENTITY_TYPE_VALUES, name="analytics_entity_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "timestamp", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("event_id", name="uq_analytics_events_event_id"),
    )
    op.create_index("ix_analytics_events_event_type", "analytics_events", ["event_type"])
    op.create_index("ix_analytics_events_user_id", "analytics_events", ["user_id"])
    op.create_index("ix_analytics_events_timestamp", "analytics_events", ["timestamp"])
    op.create_index(
        "ix_analytics_events_type_timestamp", "analytics_events", ["event_type", "timestamp"]
    )
    op.create_index("ix_analytics_events_entity", "analytics_events", ["entity_type", "entity_id"])

    # --- driver_sessions -------------------------------------------------
    op.create_table(
        "driver_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
    )
    op.create_index("ix_driver_sessions_driver_id", "driver_sessions", ["driver_id"])
    op.create_index(
        "ix_driver_sessions_driver_started", "driver_sessions", ["driver_id", "started_at"]
    )

    # --- per-entity daily metrics -----------------------------------------
    op.create_table(
        "driver_daily_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("total_jobs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_jobs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancelled_jobs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("acceptance_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("completion_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("earnings", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("distance_km", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("online_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("driver_id", "date", name="uq_driver_daily_metrics"),
    )
    op.create_index("ix_driver_daily_metrics_driver_id", "driver_daily_metrics", ["driver_id"])
    op.create_index("ix_driver_daily_metrics_date", "driver_daily_metrics", ["date"])

    op.create_table(
        "farmer_daily_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancelled_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("units_sold", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revenue", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("farmer_id", "date", name="uq_farmer_daily_metrics"),
    )
    op.create_index("ix_farmer_daily_metrics_farmer_id", "farmer_daily_metrics", ["farmer_id"])
    op.create_index("ix_farmer_daily_metrics_date", "farmer_daily_metrics", ["date"])

    op.create_table(
        "buyer_daily_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancelled_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("spending", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("buyer_id", "date", name="uq_buyer_daily_metrics"),
    )
    op.create_index("ix_buyer_daily_metrics_buyer_id", "buyer_daily_metrics", ["buyer_id"])
    op.create_index("ix_buyer_daily_metrics_date", "buyer_daily_metrics", ["date"])

    op.create_table(
        "product_daily_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("views", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("units_sold", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revenue", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("cancellations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("product_id", "date", name="uq_product_daily_metrics"),
    )
    op.create_index("ix_product_daily_metrics_product_id", "product_daily_metrics", ["product_id"])
    op.create_index("ix_product_daily_metrics_date", "product_daily_metrics", ["date"])

    op.create_table(
        "region_daily_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "region_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("regions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gmv", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("revenue", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("drivers_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("farmers_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deliveries_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("region_id", "date", name="uq_region_daily_metrics"),
    )
    op.create_index("ix_region_daily_metrics_region_id", "region_daily_metrics", ["region_id"])
    op.create_index("ix_region_daily_metrics_date", "region_daily_metrics", ["date"])

    op.create_table(
        "financial_daily_metrics",
        sa.Column("date", sa.Date(), primary_key=True),
        sa.Column("gmv", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("revenue", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("commission", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("delivery_revenue", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("refunds", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("driver_payouts", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("farmer_payouts", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("net_revenue", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("reconciliation_diff", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("reconciled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "hourly_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("hour", sa.SmallInteger(), nullable=False),
        sa.Column("orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("delivery_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_drivers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_deliveries", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("date", "hour", name="uq_hourly_metrics"),
    )
    op.create_index("ix_hourly_metrics_date", "hourly_metrics", ["date"])

    # --- alerts ----------------------------------------------------------
    op.create_table(
        "analytics_alert_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("metric", sa.String(100), nullable=False),
        sa.Column(
            "operator",
            postgresql.ENUM(*ALERT_OPERATOR_VALUES, name="alert_operator", create_type=False),
            nullable=False,
        ),
        sa.Column("threshold", sa.Numeric(12, 4), nullable=False),
        sa.Column(
            "severity",
            postgresql.ENUM(*ALERT_SEVERITY_VALUES, name="alert_severity", create_type=False),
            nullable=False,
            server_default="WARNING",
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_analytics_alert_rules_metric", "analytics_alert_rules", ["metric"])

    op.create_table(
        "analytics_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "rule_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("analytics_alert_rules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("metric", sa.String(100), nullable=False),
        sa.Column("value", sa.Numeric(12, 4), nullable=False),
        sa.Column("threshold", sa.Numeric(12, 4), nullable=False),
        sa.Column(
            "severity",
            postgresql.ENUM(*ALERT_SEVERITY_VALUES, name="alert_severity", create_type=False),
            nullable=False,
        ),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "acknowledged_by_admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_analytics_alerts_rule_id", "analytics_alerts", ["rule_id"])
    op.create_index("ix_analytics_alerts_created_at", "analytics_alerts", ["created_at"])

    # --- scheduled reports -------------------------------------------------
    op.create_table(
        "scheduled_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("report_type", sa.String(50), nullable=False),
        sa.Column(
            "format",
            postgresql.ENUM(*EXPORT_FORMAT_VALUES_CURRENT, name="export_format", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "frequency",
            postgresql.ENUM(*REPORT_FREQUENCY_VALUES, name="report_frequency", create_type=False),
            nullable=False,
        ),
        sa.Column("filters", postgresql.JSONB(), nullable=True),
        sa.Column("deliver_email", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_scheduled_reports_next_run_at", "scheduled_reports", ["next_run_at"])

    # --- metrics dictionary -------------------------------------------------
    op.create_table(
        "metrics_dictionary",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("metric_name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("formula", sa.Text(), nullable=False),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("owner", sa.String(100), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("metric_name", name="uq_metrics_dictionary_metric_name"),
    )

    # --- seed: regions -------------------------------------------------
    regions_table = sa.table(
        "regions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("code", sa.String),
        sa.column("aliases", sa.String),
    )
    op.bulk_insert(
        regions_table,
        [
            {"id": uuid.uuid4(), "name": name, "code": code, "aliases": aliases}
            for name, code, aliases in REGION_SEED
        ],
    )

    # --- seed: metrics dictionary ----------------------------------------
    metrics_table = sa.table(
        "metrics_dictionary",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("metric_name", sa.String),
        sa.column("description", sa.Text),
        sa.column("formula", sa.Text),
        sa.column("source", sa.String),
        sa.column("owner", sa.String),
    )
    op.bulk_insert(
        metrics_table,
        [
            {
                "id": uuid.uuid4(),
                "metric_name": name,
                "description": description,
                "formula": formula,
                "source": source,
                "owner": owner,
            }
            for name, description, formula, source, owner in METRICS_DICTIONARY_SEED
        ],
    )

    # --- seed: new RBAC permission codes (spec §89) -----------------------
    permissions_table = sa.table(
        "permissions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
        sa.column("description", sa.Text),
    )
    new_permission_codes = {
        "analytics.financial": (
            "View GMV/revenue/commission BI dashboards and financial reconciliation"
        ),
        "analytics.export": "Export an analytics/BI report (CSV/XLSX/PDF, incl. scheduled reports)",
        "analytics.alerts": "Manage analytics alert rules and acknowledge fired alerts",
    }
    new_permission_ids = {code: uuid.uuid4() for code in new_permission_codes}
    op.bulk_insert(
        permissions_table,
        [
            {"id": new_permission_ids[code], "code": code, "description": desc}
            for code, desc in new_permission_codes.items()
        ],
    )

    # Grant analytics.financial/export/alerts to SUPER_ADMIN and ADMIN
    # (mirrors export.run's existing narrow scoping — see
    # app/core/permissions.py); analytics.financial additionally to
    # FINANCE_MANAGER. Done as INSERT...SELECT joining on admin_roles.name
    # rather than a Python-side SELECT+bulk_insert — the latter needs a
    # live connection and breaks offline `--sql` generation, since
    # `bind.execute(...).fetchall()` returns nothing to iterate over in
    # that mode.
    for role_name in ("SUPER_ADMIN", "ADMIN"):
        for permission_id in new_permission_ids.values():
            op.execute(
                f"INSERT INTO role_permissions (admin_role_id, permission_id) "
                f"SELECT id, '{permission_id}' FROM admin_roles WHERE name = '{role_name}'"
            )
    op.execute(
        "INSERT INTO role_permissions (admin_role_id, permission_id) "
        f"SELECT id, '{new_permission_ids['analytics.financial']}' FROM admin_roles "
        "WHERE name = 'FINANCE_MANAGER'"
    )


def downgrade() -> None:
    bind = op.get_bind()

    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code IN "
        "('analytics.financial','analytics.export','analytics.alerts'))"
    )
    op.execute(
        "DELETE FROM permissions WHERE code IN "
        "('analytics.financial','analytics.export','analytics.alerts')"
    )

    op.drop_table("metrics_dictionary")

    op.drop_index("ix_scheduled_reports_next_run_at", table_name="scheduled_reports")
    op.drop_table("scheduled_reports")

    op.drop_index("ix_analytics_alerts_created_at", table_name="analytics_alerts")
    op.drop_index("ix_analytics_alerts_rule_id", table_name="analytics_alerts")
    op.drop_table("analytics_alerts")

    op.drop_index("ix_analytics_alert_rules_metric", table_name="analytics_alert_rules")
    op.drop_table("analytics_alert_rules")

    op.drop_index("ix_hourly_metrics_date", table_name="hourly_metrics")
    op.drop_table("hourly_metrics")

    op.drop_table("financial_daily_metrics")

    op.drop_index("ix_region_daily_metrics_date", table_name="region_daily_metrics")
    op.drop_index("ix_region_daily_metrics_region_id", table_name="region_daily_metrics")
    op.drop_table("region_daily_metrics")

    op.drop_index("ix_product_daily_metrics_date", table_name="product_daily_metrics")
    op.drop_index("ix_product_daily_metrics_product_id", table_name="product_daily_metrics")
    op.drop_table("product_daily_metrics")

    op.drop_index("ix_buyer_daily_metrics_date", table_name="buyer_daily_metrics")
    op.drop_index("ix_buyer_daily_metrics_buyer_id", table_name="buyer_daily_metrics")
    op.drop_table("buyer_daily_metrics")

    op.drop_index("ix_farmer_daily_metrics_date", table_name="farmer_daily_metrics")
    op.drop_index("ix_farmer_daily_metrics_farmer_id", table_name="farmer_daily_metrics")
    op.drop_table("farmer_daily_metrics")

    op.drop_index("ix_driver_daily_metrics_date", table_name="driver_daily_metrics")
    op.drop_index("ix_driver_daily_metrics_driver_id", table_name="driver_daily_metrics")
    op.drop_table("driver_daily_metrics")

    op.drop_index("ix_driver_sessions_driver_started", table_name="driver_sessions")
    op.drop_index("ix_driver_sessions_driver_id", table_name="driver_sessions")
    op.drop_table("driver_sessions")

    op.drop_index("ix_analytics_events_entity", table_name="analytics_events")
    op.drop_index("ix_analytics_events_type_timestamp", table_name="analytics_events")
    op.drop_index("ix_analytics_events_timestamp", table_name="analytics_events")
    op.drop_index("ix_analytics_events_user_id", table_name="analytics_events")
    op.drop_index("ix_analytics_events_event_type", table_name="analytics_events")
    op.drop_table("analytics_events")

    op.drop_index("ix_addresses_region_id", table_name="addresses")
    op.drop_constraint("fk_addresses_region_id_regions", "addresses", type_="foreignkey")
    op.drop_column("addresses", "region_id")

    op.drop_table("regions")

    postgresql.ENUM(name="report_frequency").drop(bind, checkfirst=True)
    postgresql.ENUM(name="alert_severity").drop(bind, checkfirst=True)
    postgresql.ENUM(name="alert_operator").drop(bind, checkfirst=True)
    postgresql.ENUM(name="analytics_entity_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="analytics_actor_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="analytics_event_type").drop(bind, checkfirst=True)

    # --- rebuild export_format without PDF (no native DROP VALUE) --------
    op.execute("UPDATE report_exports SET format = 'CSV' WHERE format::text = 'PDF'")
    old_export_format = postgresql.ENUM(*EXPORT_FORMAT_VALUES_BEFORE, name="export_format_old")
    old_export_format.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE report_exports ALTER COLUMN format "
        "TYPE export_format_old USING format::text::export_format_old"
    )
    op.execute("DROP TYPE export_format")
    op.execute("ALTER TYPE export_format_old RENAME TO export_format")

"""admin_analytics_ai_platform_intelligence

Revision ID: b3c5e7f9a1d4
Revises: ade921d28469
Create Date: 2026-08-31 00:00:00

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b3c5e7f9a1d4"
down_revision: str | None = "ade921d28469"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Each enum as it existed immediately before this migration — needed for the
# downgrade rebuild (no native DROP VALUE in Postgres).
PRODUCT_MODERATION_STATUS_VALUES_BEFORE = ["PENDING", "APPROVED", "REJECTED", "SUSPENDED"]
USER_ACCOUNT_STATUS_VALUES_BEFORE = ["ACTIVE", "BLOCKED", "SUSPENDED"]
ANALYTICS_EVENT_TYPE_VALUES_BEFORE = [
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
ANALYTICS_ENTITY_TYPE_VALUES_BEFORE = [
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

RISK_LEVEL_VALUES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
RISK_ENTITY_TYPE_VALUES = ["USER", "ORDER"]
DATA_REQUEST_TYPE_VALUES = ["EXPORT", "DELETION"]
DATA_REQUEST_STATUS_VALUES = ["PENDING", "PROCESSING", "COMPLETED", "REJECTED"]
EXPERIMENT_STATUS_VALUES = ["DRAFT", "RUNNING", "COMPLETED", "ARCHIVED"]

NEW_PERMISSION_CODES = {
    "escrows.read": "View escrow holds and balances",
    "risk.read": "View fraud/risk scores and alerts",
    "risk.manage": "Restrict a user/order flagged by risk scoring",
    "ai.read": "Use the AI admin assistant and view AI-generated insights (read-only)",
    "buyers.verify": "Approve/reject a buyer's business verification",
    "experiments.manage": "Manage A/B test experiments and variants",
    "data_requests.manage": "Review and process user data export/deletion requests",
}
# role -> subset of NEW_PERMISSION_CODES granted by default (mirrors
# app/core/permissions.py's ROLE_DEFAULT_PERMISSIONS additions for this phase).
ROLE_GRANTS = {
    "SUPER_ADMIN": list(NEW_PERMISSION_CODES),
    "ADMIN": [c for c in NEW_PERMISSION_CODES if c != "experiments.manage"],
    "MODERATOR": ["risk.read", "risk.manage", "buyers.verify", "ai.read"],
    "FINANCE_MANAGER": ["escrows.read", "risk.read", "ai.read"],
    "LOGISTICS_MANAGER": ["ai.read"],
    "SUPPORT_MANAGER": ["data_requests.manage"],
}


def upgrade() -> None:
    bind = op.get_bind()

    # --- widen existing enums -------------------------------------------------
    op.execute("ALTER TYPE product_moderation_status ADD VALUE IF NOT EXISTS 'ARCHIVED'")
    op.execute("ALTER TYPE user_account_status ADD VALUE IF NOT EXISTS 'DEACTIVATED'")
    op.execute("ALTER TYPE analytics_event_type ADD VALUE IF NOT EXISTS 'CART_CREATED'")
    op.execute("ALTER TYPE analytics_entity_type ADD VALUE IF NOT EXISTS 'CART'")

    # --- new enum types --------------------------------------------------------
    postgresql.ENUM(*RISK_LEVEL_VALUES, name="risk_level").create(bind, checkfirst=True)
    postgresql.ENUM(*RISK_ENTITY_TYPE_VALUES, name="risk_entity_type").create(bind, checkfirst=True)
    postgresql.ENUM(*DATA_REQUEST_TYPE_VALUES, name="data_request_type").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*DATA_REQUEST_STATUS_VALUES, name="data_request_status").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*EXPERIMENT_STATUS_VALUES, name="experiment_status").create(
        bind, checkfirst=True
    )

    # --- buyer_profiles: business verification --------------------------------
    op.add_column(
        "buyer_profiles",
        sa.Column(
            "verification_status",
            postgresql.ENUM(name="verification_status", create_type=False),
            nullable=False,
            server_default="APPROVED",
        ),
    )
    # Existing buyers backfilled APPROVED (above) so nobody already trading is
    # silently treated as unverified; new buyers going forward default PENDING
    # (spec §13-14's actual review-queue starting point) — matches the model's
    # Python-side `default=VerificationStatus.PENDING` for ORM-created rows.
    op.execute("ALTER TABLE buyer_profiles ALTER COLUMN verification_status SET DEFAULT 'PENDING'")
    op.create_index(
        "ix_buyer_profiles_verification_status", "buyer_profiles", ["verification_status"]
    )

    # --- buyer_search_history: zero-result search tracking ---------------------
    op.add_column("buyer_search_history", sa.Column("result_count", sa.Integer(), nullable=True))

    # --- admin_users: MFA secret -------------------------------------------------
    op.add_column(
        "admin_users", sa.Column("two_factor_secret_encrypted", sa.String(255), nullable=True)
    )

    # --- missing indexes (spec §142) --------------------------------------------
    op.create_index("ix_orders_created_at", "orders", ["created_at"])
    op.create_index("ix_payments_status", "payments", ["status"])

    # --- risk_scores -------------------------------------------------------------
    op.create_table(
        "risk_scores",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "entity_type",
            postgresql.ENUM(*RISK_ENTITY_TYPE_VALUES, name="risk_entity_type", create_type=False),
            nullable=False,
        ),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "level",
            postgresql.ENUM(*RISK_LEVEL_VALUES, name="risk_level", create_type=False),
            nullable=False,
            server_default="LOW",
        ),
        sa.Column("signals", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("entity_type", "entity_id", name="uq_risk_scores_entity"),
    )
    op.create_index("ix_risk_scores_entity_type", "risk_scores", ["entity_type"])
    op.create_index("ix_risk_scores_entity_id", "risk_scores", ["entity_id"])
    op.create_index("ix_risk_scores_level", "risk_scores", ["level"])
    op.create_index("ix_risk_scores_score", "risk_scores", ["score"])

    # --- ai_query_logs -------------------------------------------------------------
    op.create_table(
        "ai_query_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "admin_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("response_text", sa.Text(), nullable=False),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("cost", sa.Numeric(10, 4), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_ai_query_logs_category", "ai_query_logs", ["category"])

    # --- data_requests -------------------------------------------------------------
    op.create_table(
        "data_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "type",
            postgresql.ENUM(*DATA_REQUEST_TYPE_VALUES, name="data_request_type", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                *DATA_REQUEST_STATUS_VALUES, name="data_request_status", create_type=False
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("export_file_path", sa.String(500), nullable=True),
        sa.Column("processed_by_admin_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_data_requests_user_id", "data_requests", ["user_id"])
    op.create_index("ix_data_requests_status", "data_requests", ["status"])

    # --- experiments / experiment_variants / experiment_assignments -----------
    op.create_table(
        "experiments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(100), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(*EXPERIMENT_STATUS_VALUES, name="experiment_status", create_type=False),
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_experiments_key", "experiments", ["key"])
    op.create_index("ix_experiments_status", "experiments", ["status"])

    op.create_table(
        "experiment_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "experiment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("experiments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(50), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("experiment_id", "key", name="uq_experiment_variants_key"),
        sa.CheckConstraint("weight > 0", name="experiment_variant_weight_positive"),
    )

    op.create_table(
        "experiment_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "experiment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("experiments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("variant_key", sa.String(50), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("converted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("experiment_id", "user_id", name="uq_experiment_assignments_user"),
    )

    # --- seed: new RBAC permission codes ---------------------------------------
    permissions_table = sa.table(
        "permissions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
        sa.column("description", sa.Text),
    )
    new_permission_ids = {code: uuid.uuid4() for code in NEW_PERMISSION_CODES}
    op.bulk_insert(
        permissions_table,
        [
            {"id": new_permission_ids[code], "code": code, "description": desc}
            for code, desc in NEW_PERMISSION_CODES.items()
        ],
    )
    for role_name, codes in ROLE_GRANTS.items():
        for code in codes:
            permission_id = new_permission_ids[code]
            op.execute(
                "INSERT INTO role_permissions (admin_role_id, permission_id) "
                f"SELECT id, '{permission_id}' FROM admin_roles WHERE name = '{role_name}'"
            )


def downgrade() -> None:
    bind = op.get_bind()

    code_list_sql = ", ".join(f"'{code}'" for code in NEW_PERMISSION_CODES)
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        f"(SELECT id FROM permissions WHERE code IN ({code_list_sql}))"
    )
    op.execute(f"DELETE FROM permissions WHERE code IN ({code_list_sql})")

    op.drop_table("experiment_assignments")
    op.drop_table("experiment_variants")
    op.drop_index("ix_experiments_status", table_name="experiments")
    op.drop_index("ix_experiments_key", table_name="experiments")
    op.drop_table("experiments")

    op.drop_index("ix_data_requests_status", table_name="data_requests")
    op.drop_index("ix_data_requests_user_id", table_name="data_requests")
    op.drop_table("data_requests")

    op.drop_index("ix_ai_query_logs_category", table_name="ai_query_logs")
    op.drop_table("ai_query_logs")

    op.drop_index("ix_risk_scores_score", table_name="risk_scores")
    op.drop_index("ix_risk_scores_level", table_name="risk_scores")
    op.drop_index("ix_risk_scores_entity_id", table_name="risk_scores")
    op.drop_index("ix_risk_scores_entity_type", table_name="risk_scores")
    op.drop_table("risk_scores")

    op.drop_index("ix_payments_status", table_name="payments")
    op.drop_index("ix_orders_created_at", table_name="orders")

    op.drop_column("admin_users", "two_factor_secret_encrypted")
    op.drop_column("buyer_search_history", "result_count")

    op.drop_index("ix_buyer_profiles_verification_status", table_name="buyer_profiles")
    op.drop_column("buyer_profiles", "verification_status")

    postgresql.ENUM(name="experiment_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="data_request_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="data_request_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="risk_entity_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="risk_level").drop(bind, checkfirst=True)

    # --- rebuild analytics_entity_type without CART -----------------------------
    op.execute("DELETE FROM analytics_events WHERE entity_type::text = 'CART'")
    old_entity_type = postgresql.ENUM(
        *ANALYTICS_ENTITY_TYPE_VALUES_BEFORE, name="analytics_entity_type_old"
    )
    old_entity_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE analytics_events ALTER COLUMN entity_type "
        "TYPE analytics_entity_type_old USING entity_type::text::analytics_entity_type_old"
    )
    op.execute("DROP TYPE analytics_entity_type")
    op.execute("ALTER TYPE analytics_entity_type_old RENAME TO analytics_entity_type")

    # --- rebuild analytics_event_type without CART_CREATED ----------------------
    op.execute("DELETE FROM analytics_events WHERE event_type::text = 'CART_CREATED'")
    old_event_type = postgresql.ENUM(
        *ANALYTICS_EVENT_TYPE_VALUES_BEFORE, name="analytics_event_type_old"
    )
    old_event_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE analytics_events ALTER COLUMN event_type "
        "TYPE analytics_event_type_old USING event_type::text::analytics_event_type_old"
    )
    op.execute("DROP TYPE analytics_event_type")
    op.execute("ALTER TYPE analytics_event_type_old RENAME TO analytics_event_type")

    # --- rebuild user_account_status without DEACTIVATED ------------------------
    op.execute("UPDATE users SET status = 'ACTIVE' WHERE status::text = 'DEACTIVATED'")
    old_account_status = postgresql.ENUM(
        *USER_ACCOUNT_STATUS_VALUES_BEFORE, name="user_account_status_old"
    )
    old_account_status.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE users ALTER COLUMN status "
        "TYPE user_account_status_old USING status::text::user_account_status_old"
    )
    op.execute("DROP TYPE user_account_status")
    op.execute("ALTER TYPE user_account_status_old RENAME TO user_account_status")

    # --- rebuild product_moderation_status without ARCHIVED ----------------------
    op.execute(
        "UPDATE products SET moderation_status = 'SUSPENDED' "
        "WHERE moderation_status::text = 'ARCHIVED'"
    )
    old_moderation_status = postgresql.ENUM(
        *PRODUCT_MODERATION_STATUS_VALUES_BEFORE, name="product_moderation_status_old"
    )
    old_moderation_status.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE products ALTER COLUMN moderation_status "
        "TYPE product_moderation_status_old USING "
        "moderation_status::text::product_moderation_status_old"
    )
    op.execute("DROP TYPE product_moderation_status")
    op.execute("ALTER TYPE product_moderation_status_old RENAME TO product_moderation_status")

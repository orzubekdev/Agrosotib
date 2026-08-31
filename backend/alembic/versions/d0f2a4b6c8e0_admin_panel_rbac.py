"""admin_panel_rbac

Revision ID: d0f2a4b6c8e0
Revises: c8e0a2b4d6f8
Create Date: 2026-08-28 00:00:00

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d0f2a4b6c8e0"
down_revision: str | None = "c8e0a2b4d6f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORIGINAL_NOTIFICATION_TYPE_VALUES = [
    "ORDER_CREATED",
    "ORDER_CONFIRMED",
    "ORDER_CANCELLED",
    "ORDER_READY",
    "ORDER_COMPLETED",
    "NEW_ORDER",
    "FARMER_ACCEPTED",
    "DRIVER_SEARCHING",
    "DRIVER_ASSIGNED",
    "DRIVER_ARRIVED",
    "ORDER_PICKED_UP",
    "ORDER_IN_TRANSIT",
    "ORDER_DELIVERED",
    "PAYMENT_COMPLETED",
    "PAYMENT_SUCCESS",
    "PAYMENT_FAILED",
    "NEW_DRIVER_JOB",
    "JOB_CANCELLED",
    "JOB_UPDATED",
    "DELIVERY_REMINDER",
    "DELIVERY_DELAY_WARNING",
    "REFUND_REQUESTED",
    "REFUND_COMPLETED",
    "REFUND_FAILED",
    "EARNING_CREATED",
    "PAYOUT_CREATED",
    "PAYOUT_COMPLETED",
    "PAYOUT_FAILED",
]
NEW_NOTIFICATION_TYPE_VALUES_ADDED = ["SUPPORT_REPLY", "SYSTEM_ALERT"]

USER_ACCOUNT_STATUS_VALUES = ["ACTIVE", "BLOCKED", "SUSPENDED"]
ADMIN_ROLE_NAME_VALUES = [
    "SUPER_ADMIN",
    "ADMIN",
    "MODERATOR",
    "FINANCE_MANAGER",
    "LOGISTICS_MANAGER",
    "SUPPORT_MANAGER",
]
ADMIN_USER_STATUS_VALUES = ["ACTIVE", "BLOCKED"]
DRIVER_ADMIN_STATUS_VALUES = ["ACTIVE", "SUSPENDED"]
FARMER_DOCUMENT_TYPE_VALUES = ["ID", "BUSINESS_DOCUMENT", "FARM_CERTIFICATE", "OTHER"]
PRODUCT_MODERATION_STATUS_VALUES = ["PENDING", "APPROVED", "REJECTED", "SUSPENDED"]
PRODUCT_REJECTION_REASON_VALUES = [
    "INVALID_INFORMATION",
    "BAD_PHOTO",
    "WRONG_CATEGORY",
    "PROHIBITED_PRODUCT",
    "DUPLICATE",
    "OTHER",
]
SUPPORT_TICKET_CATEGORY_VALUES = [
    "PAYMENT",
    "ORDER",
    "DELIVERY",
    "PRODUCT",
    "ACCOUNT",
    "DRIVER",
    "FARMER",
    "OTHER",
]
SUPPORT_TICKET_STATUS_VALUES = ["OPEN", "IN_PROGRESS", "WAITING_USER", "RESOLVED", "CLOSED"]
SUPPORT_TICKET_PRIORITY_VALUES = ["LOW", "NORMAL", "HIGH", "URGENT"]
SUPPORT_MESSAGE_SENDER_TYPE_VALUES = ["USER", "ADMIN"]
SETTING_VALUE_TYPE_VALUES = ["STRING", "INTEGER", "DECIMAL", "BOOLEAN", "JSON"]
BACKGROUND_JOB_STATUS_VALUES = ["PENDING", "RUNNING", "SUCCESS", "FAILED"]
EXPORT_FORMAT_VALUES = ["CSV", "XLSX"]
EXPORT_STATUS_VALUES = ["PENDING", "PROCESSING", "READY", "FAILED"]

# --- Phase 11 spec §2-3 permission catalog + per-role defaults -------------
# Duplicated from app/core/permissions.py deliberately: a migration must
# stay a frozen, replayable snapshot of what it did at the time it was
# written, independent of that module's contents ever changing later.
PERMISSION_CODES = [
    "dashboard.read",
    "users.read",
    "users.update",
    "users.block",
    "farmers.read",
    "farmers.verify",
    "farmers.suspend",
    "drivers.read",
    "drivers.verify",
    "drivers.suspend",
    "vehicles.read",
    "vehicles.manage",
    "products.read",
    "products.moderate",
    "categories.manage",
    "orders.read",
    "orders.update",
    "orders.cancel",
    "deliveries.read",
    "deliveries.reassign",
    "payments.read",
    "refunds.manage",
    "payouts.manage",
    "wallets.read",
    "transactions.read",
    "reports.read",
    "analytics.read",
    "system.read",
    "system.manage",
    "audit_logs.read",
    "support.read",
    "support.manage",
    "settings.manage",
    "feature_flags.manage",
    "admin_users.manage",
    "export.run",
    "search.read",
]

_ALL = set(PERMISSION_CODES)
_MODERATOR = {
    "dashboard.read",
    "users.read",
    "farmers.read",
    "farmers.verify",
    "drivers.read",
    "products.read",
    "products.moderate",
    "categories.manage",
    "support.read",
    "support.manage",
    "analytics.read",
    "search.read",
    "audit_logs.read",
}
_FINANCE_MANAGER = {
    "dashboard.read",
    "users.read",
    "orders.read",
    "payments.read",
    "refunds.manage",
    "payouts.manage",
    "wallets.read",
    "transactions.read",
    "reports.read",
    "analytics.read",
    "search.read",
    "audit_logs.read",
}
_LOGISTICS_MANAGER = {
    "dashboard.read",
    "drivers.read",
    "drivers.verify",
    "drivers.suspend",
    "vehicles.read",
    "vehicles.manage",
    "deliveries.read",
    "deliveries.reassign",
    "orders.read",
    "analytics.read",
    "search.read",
    "audit_logs.read",
}
_SUPPORT_MANAGER = {
    "dashboard.read",
    "users.read",
    "orders.read",
    "support.read",
    "support.manage",
    "search.read",
}
_ADMIN = _ALL - {"admin_users.manage", "settings.manage", "feature_flags.manage"}

ROLE_PERMISSIONS = {
    "SUPER_ADMIN": _ALL,
    "ADMIN": _ADMIN,
    "MODERATOR": _MODERATOR,
    "FINANCE_MANAGER": _FINANCE_MANAGER,
    "LOGISTICS_MANAGER": _LOGISTICS_MANAGER,
    "SUPPORT_MANAGER": _SUPPORT_MANAGER,
}


def upgrade() -> None:
    bind = op.get_bind()

    for value in NEW_NOTIFICATION_TYPE_VALUES_ADDED:
        op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{value}'")

    user_account_status = postgresql.ENUM(*USER_ACCOUNT_STATUS_VALUES, name="user_account_status")
    user_account_status.create(bind, checkfirst=True)
    admin_role_name = postgresql.ENUM(*ADMIN_ROLE_NAME_VALUES, name="admin_role_name")
    admin_role_name.create(bind, checkfirst=True)
    admin_user_status = postgresql.ENUM(*ADMIN_USER_STATUS_VALUES, name="admin_user_status")
    admin_user_status.create(bind, checkfirst=True)
    driver_admin_status = postgresql.ENUM(*DRIVER_ADMIN_STATUS_VALUES, name="driver_admin_status")
    driver_admin_status.create(bind, checkfirst=True)
    farmer_document_type = postgresql.ENUM(
        *FARMER_DOCUMENT_TYPE_VALUES, name="farmer_document_type"
    )
    farmer_document_type.create(bind, checkfirst=True)
    product_moderation_status = postgresql.ENUM(
        *PRODUCT_MODERATION_STATUS_VALUES, name="product_moderation_status"
    )
    product_moderation_status.create(bind, checkfirst=True)
    product_rejection_reason = postgresql.ENUM(
        *PRODUCT_REJECTION_REASON_VALUES, name="product_rejection_reason"
    )
    product_rejection_reason.create(bind, checkfirst=True)
    support_ticket_category = postgresql.ENUM(
        *SUPPORT_TICKET_CATEGORY_VALUES, name="support_ticket_category"
    )
    support_ticket_category.create(bind, checkfirst=True)
    support_ticket_status = postgresql.ENUM(
        *SUPPORT_TICKET_STATUS_VALUES, name="support_ticket_status"
    )
    support_ticket_status.create(bind, checkfirst=True)
    support_ticket_priority = postgresql.ENUM(
        *SUPPORT_TICKET_PRIORITY_VALUES, name="support_ticket_priority"
    )
    support_ticket_priority.create(bind, checkfirst=True)
    support_message_sender_type = postgresql.ENUM(
        *SUPPORT_MESSAGE_SENDER_TYPE_VALUES, name="support_message_sender_type"
    )
    support_message_sender_type.create(bind, checkfirst=True)
    setting_value_type = postgresql.ENUM(*SETTING_VALUE_TYPE_VALUES, name="setting_value_type")
    setting_value_type.create(bind, checkfirst=True)
    background_job_status = postgresql.ENUM(
        *BACKGROUND_JOB_STATUS_VALUES, name="background_job_status"
    )
    background_job_status.create(bind, checkfirst=True)
    export_format = postgresql.ENUM(*EXPORT_FORMAT_VALUES, name="export_format")
    export_format.create(bind, checkfirst=True)
    export_status = postgresql.ENUM(*EXPORT_STATUS_VALUES, name="export_status")
    export_status.create(bind, checkfirst=True)

    # --- admin_roles / permissions / role_permissions / admin_users --------
    op.create_table(
        "admin_roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "name",
            postgresql.ENUM(*ADMIN_ROLE_NAME_VALUES, name="admin_role_name", create_type=False),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("name", name="uq_admin_roles_name"),
    )

    op.create_table(
        "permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )

    op.create_table(
        "role_permissions",
        sa.Column(
            "admin_role_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_roles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "permission_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )

    op.create_table(
        "admin_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column(
            "admin_role_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_roles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(*ADMIN_USER_STATUS_VALUES, name="admin_user_status", create_type=False),
            nullable=False,
            server_default="ACTIVE",
        ),
        sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_ip", sa.String(45), nullable=True),
        sa.Column("two_factor_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", name="uq_admin_users_user_id"),
        sa.UniqueConstraint("email", name="uq_admin_users_email"),
    )
    op.create_index("ix_admin_users_email", "admin_users", ["email"])
    op.create_index("ix_admin_users_status", "admin_users", ["status"])

    op.create_table(
        "admin_refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "admin_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("jti", sa.String(36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_info", sa.String(255), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("token_hash", name="uq_admin_refresh_tokens_token_hash"),
        sa.UniqueConstraint("jti", name="uq_admin_refresh_tokens_jti"),
    )
    op.create_index(
        "ix_admin_refresh_tokens_admin_user_id", "admin_refresh_tokens", ["admin_user_id"]
    )
    op.create_index("ix_admin_refresh_tokens_expires_at", "admin_refresh_tokens", ["expires_at"])
    op.create_index("ix_admin_refresh_tokens_revoked_at", "admin_refresh_tokens", ["revoked_at"])

    # --- data seed: roles + permissions + role_permissions -----------------
    now_ids: dict[str, uuid.UUID] = {name: uuid.uuid4() for name in ADMIN_ROLE_NAME_VALUES}
    admin_roles_table = sa.table(
        "admin_roles", sa.column("id", postgresql.UUID), sa.column("name", sa.String)
    )
    op.bulk_insert(
        admin_roles_table,
        [{"id": now_ids[name], "name": name} for name in ADMIN_ROLE_NAME_VALUES],
    )

    permission_ids: dict[str, uuid.UUID] = {code: uuid.uuid4() for code in PERMISSION_CODES}
    permissions_table = sa.table(
        "permissions", sa.column("id", postgresql.UUID), sa.column("code", sa.String)
    )
    op.bulk_insert(
        permissions_table,
        [{"id": permission_ids[code], "code": code} for code in PERMISSION_CODES],
    )

    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("admin_role_id", postgresql.UUID),
        sa.column("permission_id", postgresql.UUID),
    )
    role_permission_rows = [
        {"admin_role_id": now_ids[role_name], "permission_id": permission_ids[code]}
        for role_name, codes in ROLE_PERMISSIONS.items()
        for code in codes
    ]
    op.bulk_insert(role_permissions_table, role_permission_rows)

    # --- audit_logs ----------------------------------------------------
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "performed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("old_value", postgresql.JSONB(), nullable=True),
        sa.Column("new_value", postgresql.JSONB(), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_audit_logs_admin_id", "audit_logs", ["admin_id"])
    op.create_index("ix_audit_logs_performed_by_user_id", "audit_logs", ["performed_by_user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_entity_type", "audit_logs", ["entity_type"])
    op.create_index("ix_audit_logs_entity_id", "audit_logs", ["entity_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    # --- support_tickets / support_ticket_messages --------------------
    op.create_table(
        "support_tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "category",
            postgresql.ENUM(
                *SUPPORT_TICKET_CATEGORY_VALUES, name="support_ticket_category", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "priority",
            postgresql.ENUM(
                *SUPPORT_TICKET_PRIORITY_VALUES, name="support_ticket_priority", create_type=False
            ),
            nullable=False,
            server_default="NORMAL",
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                *SUPPORT_TICKET_STATUS_VALUES, name="support_ticket_status", create_type=False
            ),
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column(
            "assigned_admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_support_tickets_user_id", "support_tickets", ["user_id"])
    op.create_index("ix_support_tickets_priority", "support_tickets", ["priority"])
    op.create_index("ix_support_tickets_status", "support_tickets", ["status"])
    op.create_index(
        "ix_support_tickets_assigned_admin_id", "support_tickets", ["assigned_admin_id"]
    )

    op.create_table(
        "support_ticket_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("support_tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_type",
            postgresql.ENUM(
                *SUPPORT_MESSAGE_SENDER_TYPE_VALUES,
                name="support_message_sender_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "sender_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "sender_admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_support_ticket_messages_ticket_id", "support_ticket_messages", ["ticket_id"]
    )

    # --- platform_settings / feature_flags ------------------------------
    op.create_table(
        "platform_settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column(
            "type",
            postgresql.ENUM(
                *SETTING_VALUE_TYPE_VALUES, name="setting_value_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "feature_flags",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    # --- daily_analytics -------------------------------------------------
    op.create_table(
        "daily_analytics",
        sa.Column("date", sa.Date(), primary_key=True),
        sa.Column("total_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancelled_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gmv", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("revenue", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column("new_users", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new_farmers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new_buyers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new_drivers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_deliveries", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("refunds_total", sa.Numeric(16, 2), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    # --- background_jobs ---------------------------------------------------
    op.create_table(
        "background_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_name", sa.String(100), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                *BACKGROUND_JOB_STATUS_VALUES, name="background_job_status", create_type=False
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("last_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_background_jobs_job_name", "background_jobs", ["job_name"])
    op.create_index("ix_background_jobs_status", "background_jobs", ["status"])

    # --- report_exports ---------------------------------------------------
    op.create_table(
        "report_exports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "performed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("report_type", sa.String(50), nullable=False),
        sa.Column(
            "format",
            postgresql.ENUM(*EXPORT_FORMAT_VALUES, name="export_format", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(*EXPORT_STATUS_VALUES, name="export_status", create_type=False),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("filters", postgresql.JSONB(), nullable=True),
        sa.Column("file_url", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_report_exports_admin_id", "report_exports", ["admin_id"])

    # --- farmer_documents ---------------------------------------------------
    op.create_table(
        "farmer_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_type",
            postgresql.ENUM(
                *FARMER_DOCUMENT_TYPE_VALUES, name="farmer_document_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("document_number", sa.String(100), nullable=True),
        sa.Column("file_url", sa.String(2000), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(name="document_status", create_type=False),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_farmer_documents_farmer_id", "farmer_documents", ["farmer_id"])

    # --- existing tables: additive columns ----------------------------
    op.add_column(
        "driver_profiles",
        sa.Column(
            "admin_status",
            postgresql.ENUM(
                *DRIVER_ADMIN_STATUS_VALUES, name="driver_admin_status", create_type=False
            ),
            nullable=False,
            server_default="ACTIVE",
        ),
    )
    op.create_index("ix_driver_profiles_admin_status", "driver_profiles", ["admin_status"])

    op.add_column(
        "product_categories",
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("product_categories", sa.Column("image_url", sa.Text(), nullable=True))
    op.add_column(
        "product_categories",
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_product_categories_parent_id", "product_categories", ["parent_id"])

    op.add_column(
        "products",
        sa.Column(
            "moderation_status",
            postgresql.ENUM(
                *PRODUCT_MODERATION_STATUS_VALUES,
                name="product_moderation_status",
                create_type=False,
            ),
            nullable=False,
            server_default="APPROVED",
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "rejection_reason",
            postgresql.ENUM(
                *PRODUCT_REJECTION_REASON_VALUES, name="product_rejection_reason", create_type=False
            ),
            nullable=True,
        ),
    )
    op.create_index("ix_products_moderation_status", "products", ["moderation_status"])

    op.add_column(
        "outbox_events", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.add_column(
        "users",
        sa.Column(
            "status",
            postgresql.ENUM(
                *USER_ACCOUNT_STATUS_VALUES, name="user_account_status", create_type=False
            ),
            nullable=False,
            server_default="ACTIVE",
        ),
    )
    op.add_column("users", sa.Column("status_reason", sa.Text(), nullable=True))
    op.create_index("ix_users_status", "users", ["status"])


def downgrade() -> None:
    bind = op.get_bind()

    op.execute(
        "UPDATE notifications SET type = 'PAYMENT_SUCCESS' "
        "WHERE type::text IN ('SUPPORT_REPLY', 'SYSTEM_ALERT')"
    )
    old_notification_type = postgresql.ENUM(
        *ORIGINAL_NOTIFICATION_TYPE_VALUES, name="notification_type_old"
    )
    old_notification_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE notifications ALTER COLUMN type "
        "TYPE notification_type_old USING type::text::notification_type_old"
    )
    op.execute("DROP TYPE notification_type")
    op.execute("ALTER TYPE notification_type_old RENAME TO notification_type")

    op.drop_index("ix_users_status", table_name="users")
    op.drop_column("users", "status_reason")
    op.drop_column("users", "status")

    op.drop_column("outbox_events", "resolved_at")

    op.drop_index("ix_products_moderation_status", table_name="products")
    op.drop_column("products", "rejection_reason")
    op.drop_column("products", "moderation_status")

    op.drop_index("ix_product_categories_parent_id", table_name="product_categories")
    op.drop_column("product_categories", "sort_order")
    op.drop_column("product_categories", "image_url")
    op.drop_column("product_categories", "parent_id")

    op.drop_index("ix_driver_profiles_admin_status", table_name="driver_profiles")
    op.drop_column("driver_profiles", "admin_status")

    op.drop_index("ix_farmer_documents_farmer_id", table_name="farmer_documents")
    op.drop_table("farmer_documents")

    op.drop_index("ix_report_exports_admin_id", table_name="report_exports")
    op.drop_table("report_exports")

    op.drop_index("ix_background_jobs_status", table_name="background_jobs")
    op.drop_index("ix_background_jobs_job_name", table_name="background_jobs")
    op.drop_table("background_jobs")

    op.drop_table("daily_analytics")
    op.drop_table("feature_flags")
    op.drop_table("platform_settings")

    op.drop_index("ix_support_ticket_messages_ticket_id", table_name="support_ticket_messages")
    op.drop_table("support_ticket_messages")

    op.drop_index("ix_support_tickets_assigned_admin_id", table_name="support_tickets")
    op.drop_index("ix_support_tickets_status", table_name="support_tickets")
    op.drop_index("ix_support_tickets_priority", table_name="support_tickets")
    op.drop_index("ix_support_tickets_user_id", table_name="support_tickets")
    op.drop_table("support_tickets")

    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity_type", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_performed_by_user_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_admin_id", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_table("role_permissions")

    op.drop_index("ix_admin_refresh_tokens_revoked_at", table_name="admin_refresh_tokens")
    op.drop_index("ix_admin_refresh_tokens_expires_at", table_name="admin_refresh_tokens")
    op.drop_index("ix_admin_refresh_tokens_admin_user_id", table_name="admin_refresh_tokens")
    op.drop_table("admin_refresh_tokens")

    op.drop_index("ix_admin_users_status", table_name="admin_users")
    op.drop_index("ix_admin_users_email", table_name="admin_users")
    op.drop_table("admin_users")

    op.drop_table("permissions")
    op.drop_table("admin_roles")

    postgresql.ENUM(name="export_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="export_format").drop(bind, checkfirst=True)
    postgresql.ENUM(name="background_job_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="setting_value_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="support_message_sender_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="support_ticket_priority").drop(bind, checkfirst=True)
    postgresql.ENUM(name="support_ticket_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="support_ticket_category").drop(bind, checkfirst=True)
    postgresql.ENUM(name="product_rejection_reason").drop(bind, checkfirst=True)
    postgresql.ENUM(name="product_moderation_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="farmer_document_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="driver_admin_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="admin_user_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="admin_role_name").drop(bind, checkfirst=True)
    postgresql.ENUM(name="user_account_status").drop(bind, checkfirst=True)

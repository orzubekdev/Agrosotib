"""payment_wallet_escrow_financial

Revision ID: ade921d28469
Revises: a4f7c2e9d1b3
Create Date: 2026-08-30 00:00:00

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "ade921d28469"
down_revision: str | None = "a4f7c2e9d1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# wallet_owner_type as it existed immediately before this migration — needed
# for the downgrade rebuild (no native DROP VALUE).
WALLET_OWNER_TYPE_VALUES_BEFORE = ["FARMER", "DRIVER", "PLATFORM"]

# notification_type as it existed immediately before this migration.
NOTIFICATION_TYPE_VALUES_BEFORE = [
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
    "SUPPORT_REPLY",
    "SYSTEM_ALERT",
    "PRODUCT_BACK_IN_STOCK",
    "NEW_CHAT_MESSAGE",
    "NO_DRIVER_AVAILABLE",
    "SECURITY_ALERT",
    "SYSTEM_ANNOUNCEMENT",
    "RFQ_RECEIVED",
    "QUOTE_RECEIVED",
    "QUOTE_ACCEPTED",
]

ESCROW_STATUS_VALUES = [
    "HELD",
    "RELEASE_PENDING",
    "RELEASED",
    "REFUNDED",
    "PARTIALLY_REFUNDED",
    "DISPUTED",
]
DISPUTE_STATUS_VALUES = [
    "OPEN",
    "UNDER_REVIEW",
    "RESOLVED",
    "REJECTED",
    "REFUNDED",
    "PARTIALLY_REFUNDED",
]
DISPUTE_REASON_VALUES = [
    "PRODUCT_NOT_RECEIVED",
    "PRODUCT_NOT_AS_DESCRIBED",
    "PAYMENT_CHARGED_INCORRECTLY",
    "UNAUTHORIZED_CHARGE",
    "OTHER",
]
DISPUTE_RESOLUTION_ACTION_VALUES = ["FULL_REFUND", "PARTIAL_REFUND", "RELEASE_FUNDS", "REJECT"]
RECIPIENT_TYPE_VALUES = ["FARMER", "DRIVER", "PLATFORM"]
PAYOUT_METHOD_VALUES = ["BANK_ACCOUNT", "CARD", "WALLET", "OTHER"]


def upgrade() -> None:
    bind = op.get_bind()

    # --- wallet_owner_type: widen with BUYER --------------------------------
    op.execute("ALTER TYPE wallet_owner_type ADD VALUE IF NOT EXISTS 'BUYER'")

    # --- notification_type: widen with dispute events -----------------------
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'DISPUTE_OPENED'")
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'DISPUTE_RESOLVED'")

    # --- new enum types ------------------------------------------------------
    postgresql.ENUM(*ESCROW_STATUS_VALUES, name="escrow_status").create(bind, checkfirst=True)
    postgresql.ENUM(*DISPUTE_STATUS_VALUES, name="dispute_status").create(bind, checkfirst=True)
    postgresql.ENUM(*DISPUTE_REASON_VALUES, name="dispute_reason").create(bind, checkfirst=True)
    postgresql.ENUM(*DISPUTE_RESOLUTION_ACTION_VALUES, name="dispute_resolution_action").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*RECIPIENT_TYPE_VALUES, name="recipient_type").create(bind, checkfirst=True)
    postgresql.ENUM(*PAYOUT_METHOD_VALUES, name="payout_method").create(bind, checkfirst=True)

    # --- payments: commission rate snapshot ----------------------------------
    op.add_column(
        "payments", sa.Column("commission_rate_snapshot", sa.Numeric(5, 4), nullable=True)
    )

    # --- payouts: method + retry_count ----------------------------------------
    op.add_column(
        "payouts",
        sa.Column(
            "method",
            postgresql.ENUM(*PAYOUT_METHOD_VALUES, name="payout_method", create_type=False),
            nullable=True,
        ),
    )
    op.add_column(
        "payouts", sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0")
    )

    # --- escrows ---------------------------------------------------------------
    op.create_table(
        "escrows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column(
            "status",
            postgresql.ENUM(*ESCROW_STATUS_VALUES, name="escrow_status", create_type=False),
            nullable=False,
            server_default="HELD",
        ),
        sa.Column("release_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount > 0", name="escrow_amount_positive"),
        sa.UniqueConstraint("order_id", name="uq_escrows_order"),
    )
    op.create_index("ix_escrows_order_id", "escrows", ["order_id"])
    op.create_index("ix_escrows_status", "escrows", ["status"])
    op.create_index("ix_escrows_release_at", "escrows", ["release_at"])

    # --- disputes ------------------------------------------------------------
    op.create_table(
        "disputes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "opened_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "reason",
            postgresql.ENUM(*DISPUTE_REASON_VALUES, name="dispute_reason", create_type=False),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(*DISPUTE_STATUS_VALUES, name="dispute_status", create_type=False),
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column(
            "resolution_action",
            postgresql.ENUM(
                *DISPUTE_RESOLUTION_ACTION_VALUES,
                name="dispute_resolution_action",
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_by_admin_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_disputes_order_id", "disputes", ["order_id"])
    op.create_index("ix_disputes_status", "disputes", ["status"])

    # --- commission_rules ------------------------------------------------------
    op.create_table(
        "commission_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "seller_type",
            postgresql.ENUM(*RECIPIENT_TYPE_VALUES, name="recipient_type", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("percentage", sa.Numeric(5, 4), nullable=True),
        sa.Column("fixed_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("min_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("max_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("active_from", sa.Date(), nullable=True),
        sa.Column("active_to", sa.Date(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_commission_rules_seller_type", "commission_rules", ["seller_type"])

    # --- seed: new RBAC permission codes ---------------------------------------
    new_permission_codes = {
        "disputes.manage": "Review and resolve payment disputes",
        "commission_rules.manage": "Manage commission rule table",
    }
    permissions_table = sa.table(
        "permissions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
        sa.column("description", sa.Text),
    )
    new_permission_ids = {code: uuid.uuid4() for code in new_permission_codes}
    op.bulk_insert(
        permissions_table,
        [
            {"id": new_permission_ids[code], "code": code, "description": desc}
            for code, desc in new_permission_codes.items()
        ],
    )
    for role_name in ("SUPER_ADMIN", "ADMIN", "FINANCE_MANAGER"):
        for permission_id in new_permission_ids.values():
            op.execute(
                f"INSERT INTO role_permissions (admin_role_id, permission_id) "
                f"SELECT id, '{permission_id}' FROM admin_roles WHERE name = '{role_name}'"
            )


def downgrade() -> None:
    bind = op.get_bind()

    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code IN "
        "('disputes.manage','commission_rules.manage'))"
    )
    op.execute(
        "DELETE FROM permissions WHERE code IN ('disputes.manage','commission_rules.manage')"
    )

    op.drop_index("ix_commission_rules_seller_type", table_name="commission_rules")
    op.drop_table("commission_rules")

    op.drop_index("ix_disputes_status", table_name="disputes")
    op.drop_index("ix_disputes_order_id", table_name="disputes")
    op.drop_table("disputes")

    op.drop_index("ix_escrows_release_at", table_name="escrows")
    op.drop_index("ix_escrows_status", table_name="escrows")
    op.drop_index("ix_escrows_order_id", table_name="escrows")
    op.drop_table("escrows")

    op.drop_column("payouts", "retry_count")
    op.drop_column("payouts", "method")

    op.drop_column("payments", "commission_rate_snapshot")

    postgresql.ENUM(name="payout_method").drop(bind, checkfirst=True)
    postgresql.ENUM(name="recipient_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="dispute_resolution_action").drop(bind, checkfirst=True)
    postgresql.ENUM(name="dispute_reason").drop(bind, checkfirst=True)
    postgresql.ENUM(name="dispute_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="escrow_status").drop(bind, checkfirst=True)

    # --- rebuild notification_type without dispute events -------------------
    op.execute(
        "UPDATE notifications SET type = 'SYSTEM_ALERT' WHERE type::text IN "
        "('DISPUTE_OPENED', 'DISPUTE_RESOLVED')"
    )
    old_notification_type = postgresql.ENUM(
        *NOTIFICATION_TYPE_VALUES_BEFORE, name="notification_type_old"
    )
    old_notification_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE notifications ALTER COLUMN type "
        "TYPE notification_type_old USING type::text::notification_type_old"
    )
    op.execute("DROP TYPE notification_type")
    op.execute("ALTER TYPE notification_type_old RENAME TO notification_type")

    # --- rebuild wallet_owner_type without BUYER (no native DROP VALUE) -----
    op.execute("DELETE FROM wallets WHERE owner_type::text = 'BUYER'")
    old_wallet_owner_type = postgresql.ENUM(
        *WALLET_OWNER_TYPE_VALUES_BEFORE, name="wallet_owner_type_old"
    )
    old_wallet_owner_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE wallets ALTER COLUMN owner_type "
        "TYPE wallet_owner_type_old USING owner_type::text::wallet_owner_type_old"
    )
    op.execute(
        "ALTER TABLE payouts ALTER COLUMN owner_type "
        "TYPE wallet_owner_type_old USING owner_type::text::wallet_owner_type_old"
    )
    op.execute("DROP TYPE wallet_owner_type")
    op.execute("ALTER TYPE wallet_owner_type_old RENAME TO wallet_owner_type")

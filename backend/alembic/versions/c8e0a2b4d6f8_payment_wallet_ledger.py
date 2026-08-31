"""payment_wallet_ledger

Revision ID: c8e0a2b4d6f8
Revises: b6d8f0a2c4e6
Create Date: 2026-08-28 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c8e0a2b4d6f8"
down_revision: str | None = "b6d8f0a2c4e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORIGINAL_PAYMENT_STATUS_VALUES = ["PENDING", "PROCESSING", "PAID", "FAILED", "REFUNDED"]
NEW_PAYMENT_STATUS_VALUES_ADDED = ["CANCELLED", "REFUND_PENDING", "PARTIALLY_REFUNDED"]
NEW_PAYMENT_STATUS_VALUES = [*ORIGINAL_PAYMENT_STATUS_VALUES, *NEW_PAYMENT_STATUS_VALUES_ADDED]

PAYMENT_METHOD_VALUES = ["MOCK", "CARD", "BANK_CARD", "ONLINE", "CASH", "OTHER"]
LEDGER_TRANSACTION_TYPE_VALUES = [
    "BUYER_PAYMENT",
    "FARMER_EARNING",
    "DRIVER_EARNING",
    "PLATFORM_COMMISSION",
    "DELIVERY_FEE",
    "REFUND",
    "PAYOUT",
    "ADJUSTMENT",
]
LEDGER_ENTRY_STATUS_VALUES = ["POSTED", "REVERSED"]
WALLET_OWNER_TYPE_VALUES = ["FARMER", "DRIVER", "PLATFORM"]
WALLET_BALANCE_FIELD_VALUES = ["AVAILABLE", "PENDING"]
PAYOUT_STATUS_VALUES = ["PENDING", "PROCESSING", "COMPLETED", "FAILED", "CANCELLED"]
REFUND_TYPE_VALUES = ["FULL_REFUND", "PARTIAL_REFUND"]
REFUND_REASON_VALUES = [
    "PRODUCT_UNAVAILABLE",
    "DAMAGED_PRODUCT",
    "WRONG_PRODUCT",
    "DELIVERY_FAILURE",
    "BUYER_REQUEST",
    "FARMER_REQUEST",
    "ADMIN_ADJUSTMENT",
    "OTHER",
]
REFUND_STATUS_VALUES = [
    "REFUND_PENDING",
    "APPROVED",
    "REJECTED",
    "PROCESSING",
    "REFUNDED",
    "FAILED",
]

NEW_NOTIFICATION_TYPE_VALUES_ADDED = [
    "REFUND_REQUESTED",
    "REFUND_COMPLETED",
    "REFUND_FAILED",
    "EARNING_CREATED",
    "PAYOUT_CREATED",
    "PAYOUT_COMPLETED",
    "PAYOUT_FAILED",
]


def upgrade() -> None:
    bind = op.get_bind()

    for value in NEW_PAYMENT_STATUS_VALUES_ADDED:
        op.execute(f"ALTER TYPE payment_status ADD VALUE IF NOT EXISTS '{value}'")
    for value in NEW_NOTIFICATION_TYPE_VALUES_ADDED:
        op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{value}'")

    payment_method = postgresql.ENUM(*PAYMENT_METHOD_VALUES, name="payment_method")
    payment_method.create(bind, checkfirst=True)
    ledger_transaction_type = postgresql.ENUM(
        *LEDGER_TRANSACTION_TYPE_VALUES, name="ledger_transaction_type"
    )
    ledger_transaction_type.create(bind, checkfirst=True)
    ledger_entry_status = postgresql.ENUM(*LEDGER_ENTRY_STATUS_VALUES, name="ledger_entry_status")
    ledger_entry_status.create(bind, checkfirst=True)
    wallet_owner_type = postgresql.ENUM(*WALLET_OWNER_TYPE_VALUES, name="wallet_owner_type")
    wallet_owner_type.create(bind, checkfirst=True)
    wallet_balance_field = postgresql.ENUM(
        *WALLET_BALANCE_FIELD_VALUES, name="wallet_balance_field"
    )
    wallet_balance_field.create(bind, checkfirst=True)
    payout_status = postgresql.ENUM(*PAYOUT_STATUS_VALUES, name="payout_status")
    payout_status.create(bind, checkfirst=True)
    refund_type = postgresql.ENUM(*REFUND_TYPE_VALUES, name="refund_type")
    refund_type.create(bind, checkfirst=True)
    refund_reason = postgresql.ENUM(*REFUND_REASON_VALUES, name="refund_reason")
    refund_reason.create(bind, checkfirst=True)
    refund_status = postgresql.ENUM(*REFUND_STATUS_VALUES, name="refund_status")
    refund_status.create(bind, checkfirst=True)

    # --- payments: new columns ------------------------------------------
    op.add_column(
        "payments",
        sa.Column(
            "order_group_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("order_groups.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "payments",
        sa.Column(
            "payment_method",
            postgresql.ENUM(*PAYMENT_METHOD_VALUES, name="payment_method", create_type=False),
            nullable=False,
            server_default="MOCK",
        ),
    )
    op.add_column("payments", sa.Column("idempotency_key", sa.String(100), nullable=True))
    op.add_column(
        "payments",
        sa.Column("refunded_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
    )
    op.add_column("payments", sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint(
        "uq_payments_buyer_idempotency", "payments", ["buyer_id", "idempotency_key"]
    )
    op.create_index("ix_payments_order_group_id", "payments", ["order_group_id"])
    op.create_index("ix_payments_buyer_id", "payments", ["buyer_id"])
    op.create_index("ix_payments_status", "payments", ["status"])
    op.create_index("ix_payments_provider_transaction_id", "payments", ["provider_transaction_id"])

    # --- payment_attempts -------------------------------------------------
    op.create_table(
        "payment_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column(
            "provider",
            postgresql.ENUM(name="payment_provider", create_type=False),
            nullable=False,
        ),
        sa.Column("provider_payment_id", sa.String(255), nullable=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column(
            "status", postgresql.ENUM(name="payment_status", create_type=False), nullable=False
        ),
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("payment_id", "attempt_number", name="uq_payment_attempts_number"),
    )
    op.create_index("ix_payment_attempts_payment_id", "payment_attempts", ["payment_id"])

    # --- payment_webhooks ---------------------------------------------------
    op.create_table(
        "payment_webhooks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "provider",
            postgresql.ENUM(name="payment_provider", create_type=False),
            nullable=False,
        ),
        sa.Column("event_id", sa.String(255), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("provider_payment_id", sa.String(255), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("signature_valid", sa.Boolean(), nullable=False),
        sa.Column("processed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("provider", "event_id", name="uq_payment_webhooks_event"),
    )

    # --- financial_transactions (double-entry ledger) ----------------------
    op.create_table(
        "financial_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("transaction_number", sa.String(30), nullable=False),
        sa.Column(
            "type",
            postgresql.ENUM(
                *LEDGER_TRANSACTION_TYPE_VALUES, name="ledger_transaction_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("reference_type", sa.String(30), nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_account", sa.String(80), nullable=False),
        sa.Column("to_account", sa.String(80), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column(
            "status",
            postgresql.ENUM(
                *LEDGER_ENTRY_STATUS_VALUES, name="ledger_entry_status", create_type=False
            ),
            nullable=False,
            server_default="POSTED",
        ),
        sa.Column(
            "reversal_of_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("financial_transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("entry_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("transaction_number", name="uq_financial_transactions_number"),
    )
    op.create_index("ix_financial_transactions_type", "financial_transactions", ["type"])
    op.create_index(
        "ix_financial_transactions_reference",
        "financial_transactions",
        ["reference_type", "reference_id"],
    )
    op.create_index(
        "ix_financial_transactions_created_at", "financial_transactions", ["created_at"]
    )

    # --- wallets + wallet_transactions ---------------------------------
    op.create_table(
        "wallets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_type",
            postgresql.ENUM(*WALLET_OWNER_TYPE_VALUES, name="wallet_owner_type", create_type=False),
            nullable=False,
        ),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column("available_balance", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("pending_balance", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("available_balance >= 0", name="available_balance_non_negative"),
        sa.CheckConstraint("pending_balance >= 0", name="pending_balance_non_negative"),
        sa.UniqueConstraint("owner_type", "owner_id", name="uq_wallets_owner"),
    )
    op.create_index("ix_wallets_owner_type", "wallets", ["owner_type"])
    op.create_index("ix_wallets_owner_id", "wallets", ["owner_id"])

    op.create_table(
        "wallet_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "wallet_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("wallets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "balance_field",
            postgresql.ENUM(
                *WALLET_BALANCE_FIELD_VALUES, name="wallet_balance_field", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("balance_before", sa.Numeric(12, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(12, 2), nullable=False),
        sa.Column("financial_transaction_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("description", sa.String(255), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_wallet_transactions_wallet_id", "wallet_transactions", ["wallet_id"])
    op.create_index("ix_wallet_transactions_created_at", "wallet_transactions", ["created_at"])

    # --- payouts -------------------------------------------------------
    op.create_table(
        "payouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_type",
            postgresql.ENUM(*WALLET_OWNER_TYPE_VALUES, name="wallet_owner_type", create_type=False),
            nullable=False,
        ),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column("destination", sa.String(255), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(*PAYOUT_STATUS_VALUES, name="payout_status", create_type=False),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("failed_reason", sa.String(255), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_by_admin_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount > 0", name="payout_amount_positive"),
    )
    op.create_index("ix_payouts_owner_type", "payouts", ["owner_type"])
    op.create_index("ix_payouts_owner_id", "payouts", ["owner_id"])
    op.create_index("ix_payouts_status", "payouts", ["status"])
    op.create_index("ix_payouts_created_at", "payouts", ["created_at"])

    # --- refunds -------------------------------------------------------
    op.create_table(
        "refunds",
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
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "order_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("order_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "type",
            postgresql.ENUM(*REFUND_TYPE_VALUES, name="refund_type", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "reason",
            postgresql.ENUM(*REFUND_REASON_VALUES, name="refund_reason", create_type=False),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column(
            "status",
            postgresql.ENUM(*REFUND_STATUS_VALUES, name="refund_status", create_type=False),
            nullable=False,
            server_default="REFUND_PENDING",
        ),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "reviewed_by_admin_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("provider_refund_id", sa.String(255), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount > 0", name="refund_amount_positive"),
    )
    op.create_index("ix_refunds_order_id", "refunds", ["order_id"])
    op.create_index("ix_refunds_status", "refunds", ["status"])

    # --- financial_audit_logs -----------------------------------------
    op.create_table(
        "financial_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("reference_type", sa.String(30), nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "performed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("log_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_financial_audit_logs_action", "financial_audit_logs", ["action"])
    op.create_index(
        "ix_financial_audit_logs_reference_id", "financial_audit_logs", ["reference_id"]
    )
    op.create_index("ix_financial_audit_logs_created_at", "financial_audit_logs", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_financial_audit_logs_created_at", table_name="financial_audit_logs")
    op.drop_index("ix_financial_audit_logs_reference_id", table_name="financial_audit_logs")
    op.drop_index("ix_financial_audit_logs_action", table_name="financial_audit_logs")
    op.drop_table("financial_audit_logs")

    op.drop_index("ix_refunds_status", table_name="refunds")
    op.drop_index("ix_refunds_order_id", table_name="refunds")
    op.drop_table("refunds")

    op.drop_index("ix_payouts_created_at", table_name="payouts")
    op.drop_index("ix_payouts_status", table_name="payouts")
    op.drop_index("ix_payouts_owner_id", table_name="payouts")
    op.drop_index("ix_payouts_owner_type", table_name="payouts")
    op.drop_table("payouts")

    op.drop_index("ix_wallet_transactions_created_at", table_name="wallet_transactions")
    op.drop_index("ix_wallet_transactions_wallet_id", table_name="wallet_transactions")
    op.drop_table("wallet_transactions")

    op.drop_index("ix_wallets_owner_id", table_name="wallets")
    op.drop_index("ix_wallets_owner_type", table_name="wallets")
    op.drop_table("wallets")

    op.drop_index("ix_financial_transactions_created_at", table_name="financial_transactions")
    op.drop_index("ix_financial_transactions_reference", table_name="financial_transactions")
    op.drop_index("ix_financial_transactions_type", table_name="financial_transactions")
    op.drop_table("financial_transactions")

    op.drop_table("payment_webhooks")

    op.drop_index("ix_payment_attempts_payment_id", table_name="payment_attempts")
    op.drop_table("payment_attempts")

    op.drop_index("ix_payments_provider_transaction_id", table_name="payments")
    op.drop_index("ix_payments_status", table_name="payments")
    op.drop_index("ix_payments_buyer_id", table_name="payments")
    op.drop_index("ix_payments_order_group_id", table_name="payments")
    op.drop_constraint("uq_payments_buyer_idempotency", "payments", type_="unique")
    op.drop_column("payments", "failed_at")
    op.drop_column("payments", "refunded_amount")
    op.drop_column("payments", "idempotency_key")
    op.drop_column("payments", "payment_method")
    op.drop_column("payments", "order_group_id")

    postgresql.ENUM(name="refund_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="refund_reason").drop(bind, checkfirst=True)
    postgresql.ENUM(name="refund_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="payout_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="wallet_balance_field").drop(bind, checkfirst=True)
    postgresql.ENUM(name="wallet_owner_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="ledger_entry_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="ledger_transaction_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="payment_method").drop(bind, checkfirst=True)

    # Postgres has no ALTER TYPE ... DROP VALUE — shrink payment_status back
    # to its original 5 values via a freshly-created type, same pattern as
    # every other enum-narrowing downgrade in this project.
    op.execute("UPDATE payments SET status = 'FAILED' WHERE status::text = 'CANCELLED'")
    op.execute(
        "UPDATE payments SET status = 'PAID' "
        "WHERE status::text IN ('REFUND_PENDING', 'PARTIALLY_REFUNDED')"
    )
    old_type = postgresql.ENUM(*ORIGINAL_PAYMENT_STATUS_VALUES, name="payment_status_old")
    old_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE payments ALTER COLUMN status "
        "TYPE payment_status_old USING status::text::payment_status_old"
    )
    op.execute("DROP TYPE payment_status")
    op.execute("ALTER TYPE payment_status_old RENAME TO payment_status")

    original_notification_type_values = [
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
    ]
    op.execute(
        "UPDATE notifications SET type = 'PAYMENT_FAILED' WHERE type::text = 'REFUND_FAILED'"
    )
    op.execute(
        "UPDATE notifications SET type = 'PAYMENT_SUCCESS' "
        "WHERE type::text IN ('REFUND_REQUESTED', 'REFUND_COMPLETED', 'PAYOUT_CREATED', "
        "'PAYOUT_COMPLETED', 'EARNING_CREATED')"
    )
    op.execute(
        "UPDATE notifications SET type = 'PAYMENT_FAILED' WHERE type::text = 'PAYOUT_FAILED'"
    )
    old_notification_type = postgresql.ENUM(
        *original_notification_type_values, name="notification_type_old"
    )
    old_notification_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE notifications ALTER COLUMN type "
        "TYPE notification_type_old USING type::text::notification_type_old"
    )
    op.execute("DROP TYPE notification_type")
    op.execute("ALTER TYPE notification_type_old RENAME TO notification_type")

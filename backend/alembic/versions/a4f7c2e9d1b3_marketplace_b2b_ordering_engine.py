"""marketplace_b2b_ordering_engine

Revision ID: a4f7c2e9d1b3
Revises: ef26b4d92d00
Create Date: 2026-08-30 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a4f7c2e9d1b3"
down_revision: str | None = "ef26b4d92d00"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# ProductUnit as it existed immediately before this migration — needed for
# the downgrade rebuild (no native DROP VALUE).
PRODUCT_UNIT_VALUES_BEFORE = ["KG", "TON", "LITER", "PIECE", "BOX"]
PRODUCT_UNIT_VALUES_AFTER = [*PRODUCT_UNIT_VALUES_BEFORE, "BAG", "CRATE"]

QUALITY_GRADE_VALUES = ["PREMIUM", "A", "B", "STANDARD"]
PRODUCT_REPORT_REASON_VALUES = [
    "FAKE_PRODUCT",
    "WRONG_PRICE",
    "WRONG_DESCRIPTION",
    "LOW_QUALITY",
    "FRAUD",
    "OTHER",
]
INVENTORY_TRANSACTION_TYPE_VALUES = ["SALE", "RESERVATION", "RELEASE", "ADJUSTMENT", "RESTOCK"]
RFQ_STATUS_VALUES = ["OPEN", "QUOTED", "ACCEPTED", "CANCELLED", "EXPIRED"]
QUOTE_STATUS_VALUES = ["PENDING", "ACCEPTED", "REJECTED", "EXPIRED", "CANCELLED"]
RECURRING_ORDER_STATUS_VALUES = ["ACTIVE", "PAUSED", "CANCELLED", "COMPLETED"]
RECURRING_ORDER_FREQUENCY_VALUES = ["WEEKLY", "MONTHLY"]
BULK_IMPORT_STATUS_VALUES = ["QUEUED", "PROCESSING", "COMPLETED", "FAILED"]

# notification_type as it existed immediately before this migration — needed
# for the downgrade rebuild (no native DROP VALUE).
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
]


def upgrade() -> None:
    bind = op.get_bind()

    # --- product_unit: widen with BAG/CRATE ---------------------------------
    op.execute("ALTER TYPE product_unit ADD VALUE IF NOT EXISTS 'BAG'")
    op.execute("ALTER TYPE product_unit ADD VALUE IF NOT EXISTS 'CRATE'")

    # --- notification_type: widen with RFQ/Quote events ---------------------
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'RFQ_RECEIVED'")
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'QUOTE_RECEIVED'")
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'QUOTE_ACCEPTED'")

    # --- new enum types ------------------------------------------------------
    postgresql.ENUM(*QUALITY_GRADE_VALUES, name="quality_grade").create(bind, checkfirst=True)
    postgresql.ENUM(*PRODUCT_REPORT_REASON_VALUES, name="product_report_reason").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*INVENTORY_TRANSACTION_TYPE_VALUES, name="inventory_transaction_type").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*RFQ_STATUS_VALUES, name="rfq_status").create(bind, checkfirst=True)
    postgresql.ENUM(*QUOTE_STATUS_VALUES, name="quote_status").create(bind, checkfirst=True)
    postgresql.ENUM(*RECURRING_ORDER_STATUS_VALUES, name="recurring_order_status").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*RECURRING_ORDER_FREQUENCY_VALUES, name="recurring_order_frequency").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*BULK_IMPORT_STATUS_VALUES, name="bulk_import_status").create(
        bind, checkfirst=True
    )

    # --- products: new columns ------------------------------------------------
    op.add_column("products", sa.Column("expiry_date", sa.Date(), nullable=True))
    op.add_column(
        "products",
        sa.Column(
            "quality_grade",
            postgresql.ENUM(*QUALITY_GRADE_VALUES, name="quality_grade", create_type=False),
            nullable=True,
        ),
    )
    op.add_column("products", sa.Column("origin_region", sa.String(100), nullable=True))
    op.add_column("products", sa.Column("sku", sa.String(40), nullable=True))
    op.create_index("ix_products_sku", "products", ["sku"], unique=True)

    # --- product_images: is_primary -------------------------------------------
    op.add_column(
        "product_images",
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    # --- product_price_tiers ---------------------------------------------------
    op.create_table(
        "product_price_tiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("min_quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("max_quantity", sa.Numeric(10, 2), nullable=True),
        sa.Column("price_per_unit", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_product_price_tiers_product_id", "product_price_tiers", ["product_id"])

    # --- product_reports ---------------------------------------------------------
    op.create_table(
        "product_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reporter_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reason",
            postgresql.ENUM(
                *PRODUCT_REPORT_REASON_VALUES, name="product_report_reason", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_product_reports_product_id", "product_reports", ["product_id"])

    # --- product_price_history -----------------------------------------------
    op.create_table(
        "product_price_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("old_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("new_price", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "changed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_product_price_history_product_id", "product_price_history", ["product_id"])
    op.create_index("ix_product_price_history_created_at", "product_price_history", ["created_at"])

    # --- inventory_transactions ------------------------------------------------
    op.create_table(
        "inventory_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "type",
            postgresql.ENUM(
                *INVENTORY_TRANSACTION_TYPE_VALUES,
                name="inventory_transaction_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_inventory_transactions_product_id", "inventory_transactions", ["product_id"]
    )
    op.create_index("ix_inventory_transactions_type", "inventory_transactions", ["type"])
    op.create_index(
        "ix_inventory_transactions_created_at", "inventory_transactions", ["created_at"]
    )

    # --- rfqs / quotes -----------------------------------------------------------
    op.create_table(
        "rfqs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column("target_price", sa.Numeric(12, 2), nullable=True),
        sa.Column(
            "delivery_location_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("addresses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("required_date", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(*RFQ_STATUS_VALUES, name="rfq_status", create_type=False),
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_rfqs_buyer_id", "rfqs", ["buyer_id"])
    op.create_index("ix_rfqs_status", "rfqs", ["status"])

    op.create_table(
        "quotes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "rfq_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rfqs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(12, 2), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(*QUOTE_STATUS_VALUES, name="quote_status", create_type=False),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_quotes_rfq_id", "quotes", ["rfq_id"])
    op.create_index("ix_quotes_farmer_id", "quotes", ["farmer_id"])
    op.create_index("ix_quotes_status", "quotes", ["status"])

    # --- recurring_orders -------------------------------------------------------
    op.create_table(
        "recurring_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "delivery_address_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("addresses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "frequency",
            postgresql.ENUM(
                *RECURRING_ORDER_FREQUENCY_VALUES,
                name="recurring_order_frequency",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("schedule_day", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                *RECURRING_ORDER_STATUS_VALUES, name="recurring_order_status", create_type=False
            ),
            nullable=False,
            server_default="ACTIVE",
        ),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_recurring_orders_buyer_id", "recurring_orders", ["buyer_id"])
    op.create_index("ix_recurring_orders_status", "recurring_orders", ["status"])

    # --- invoices ------------------------------------------------------------------
    op.create_table(
        "invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("invoice_number", sa.String(30), nullable=False, unique=True),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_rate", sa.Numeric(5, 4), nullable=False, server_default="0"),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_invoices_order_id", "invoices", ["order_id"], unique=True)

    # --- product_bulk_import_jobs -----------------------------------------------
    op.create_table(
        "product_bulk_import_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farmer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farmer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_url", sa.Text(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                *BULK_IMPORT_STATUS_VALUES, name="bulk_import_status", create_type=False
            ),
            nullable=False,
            server_default="QUEUED",
        ),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_product_bulk_import_jobs_farmer_id", "product_bulk_import_jobs", ["farmer_id"]
    )
    op.create_index("ix_product_bulk_import_jobs_status", "product_bulk_import_jobs", ["status"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_product_bulk_import_jobs_status", table_name="product_bulk_import_jobs")
    op.drop_index("ix_product_bulk_import_jobs_farmer_id", table_name="product_bulk_import_jobs")
    op.drop_table("product_bulk_import_jobs")

    op.drop_index("ix_invoices_order_id", table_name="invoices")
    op.drop_table("invoices")

    op.drop_index("ix_recurring_orders_status", table_name="recurring_orders")
    op.drop_index("ix_recurring_orders_buyer_id", table_name="recurring_orders")
    op.drop_table("recurring_orders")

    op.drop_index("ix_quotes_status", table_name="quotes")
    op.drop_index("ix_quotes_farmer_id", table_name="quotes")
    op.drop_index("ix_quotes_rfq_id", table_name="quotes")
    op.drop_table("quotes")

    op.drop_index("ix_rfqs_status", table_name="rfqs")
    op.drop_index("ix_rfqs_buyer_id", table_name="rfqs")
    op.drop_table("rfqs")

    op.drop_index("ix_inventory_transactions_created_at", table_name="inventory_transactions")
    op.drop_index("ix_inventory_transactions_type", table_name="inventory_transactions")
    op.drop_index("ix_inventory_transactions_product_id", table_name="inventory_transactions")
    op.drop_table("inventory_transactions")

    op.drop_index("ix_product_price_history_created_at", table_name="product_price_history")
    op.drop_index("ix_product_price_history_product_id", table_name="product_price_history")
    op.drop_table("product_price_history")

    op.drop_index("ix_product_reports_product_id", table_name="product_reports")
    op.drop_table("product_reports")

    op.drop_index("ix_product_price_tiers_product_id", table_name="product_price_tiers")
    op.drop_table("product_price_tiers")

    op.drop_column("product_images", "is_primary")

    op.drop_index("ix_products_sku", table_name="products")
    op.drop_column("products", "sku")
    op.drop_column("products", "origin_region")
    op.drop_column("products", "quality_grade")
    op.drop_column("products", "expiry_date")

    postgresql.ENUM(name="bulk_import_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="recurring_order_frequency").drop(bind, checkfirst=True)
    postgresql.ENUM(name="recurring_order_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="quote_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="rfq_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="inventory_transaction_type").drop(bind, checkfirst=True)
    postgresql.ENUM(name="product_report_reason").drop(bind, checkfirst=True)
    postgresql.ENUM(name="quality_grade").drop(bind, checkfirst=True)

    # --- rebuild product_unit without BAG/CRATE (no native DROP VALUE) -----
    op.execute("UPDATE products SET unit = 'PIECE' WHERE unit::text IN ('BAG', 'CRATE')")
    old_product_unit = postgresql.ENUM(*PRODUCT_UNIT_VALUES_BEFORE, name="product_unit_old")
    old_product_unit.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE products ALTER COLUMN unit "
        "TYPE product_unit_old USING unit::text::product_unit_old"
    )
    op.execute("DROP TYPE product_unit")
    op.execute("ALTER TYPE product_unit_old RENAME TO product_unit")

    # --- rebuild notification_type without RFQ/Quote events ----------------
    op.execute(
        "UPDATE notifications SET type = 'SYSTEM_ALERT' WHERE type::text IN "
        "('RFQ_RECEIVED', 'QUOTE_RECEIVED', 'QUOTE_ACCEPTED')"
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

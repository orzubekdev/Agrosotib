"""marketplace_search_cart_checkout

Revision ID: e2f4a6c8b0d2
Revises: d0f2a4b6c8e0
Create Date: 2026-08-29 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e2f4a6c8b0d2"
down_revision: str | None = "d0f2a4b6c8e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STOCK_RESERVATION_STATUS_VALUES = ["RESERVED", "RELEASED", "SOLD"]
NEW_NOTIFICATION_TYPE_VALUES_ADDED = ["PRODUCT_BACK_IN_STOCK"]


def upgrade() -> None:
    bind = op.get_bind()

    for value in NEW_NOTIFICATION_TYPE_VALUES_ADDED:
        op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{value}'")

    stock_reservation_status = postgresql.ENUM(
        *STOCK_RESERVATION_STATUS_VALUES, name="stock_reservation_status"
    )
    stock_reservation_status.create(bind, checkfirst=True)

    # --- stock_reservations --------------------------------------------
    op.create_table(
        "stock_reservations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "order_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("order_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                *STOCK_RESERVATION_STATUS_VALUES, name="stock_reservation_status", create_type=False
            ),
            nullable=False,
            server_default="RESERVED",
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("quantity > 0", name="stock_reservation_quantity_positive"),
    )
    op.create_index("ix_stock_reservations_product_id", "stock_reservations", ["product_id"])
    op.create_index("ix_stock_reservations_order_item_id", "stock_reservations", ["order_item_id"])
    op.create_index("ix_stock_reservations_status", "stock_reservations", ["status"])
    op.create_index(
        "ix_stock_reservations_status_expires", "stock_reservations", ["status", "expires_at"]
    )

    # --- product_reviews -------------------------------------------------
    op.create_table(
        "product_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "order_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("order_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("images", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="product_review_rating_range"),
        sa.UniqueConstraint("order_item_id", name="uq_product_reviews_order_item_id"),
    )
    op.create_index("ix_product_reviews_product_id", "product_reviews", ["product_id"])
    op.create_index("ix_product_reviews_buyer_id", "product_reviews", ["buyer_id"])

    # --- product_stock_alerts -------------------------------------------
    op.create_table(
        "product_stock_alerts",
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
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("buyer_id", "product_id", name="uq_stock_alerts_buyer_product"),
    )
    op.create_index("ix_product_stock_alerts_buyer_id", "product_stock_alerts", ["buyer_id"])
    op.create_index("ix_product_stock_alerts_product_id", "product_stock_alerts", ["product_id"])

    # --- buyer_search_history --------------------------------------------
    op.create_table(
        "buyer_search_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("query", sa.String(255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_buyer_search_history_buyer_created", "buyer_search_history", ["buyer_id", "created_at"]
    )

    # --- existing tables: additive columns --------------------------------
    op.add_column("products", sa.Column("average_rating", sa.Numeric(3, 2), nullable=True))
    op.add_column(
        "products", sa.Column("review_count", sa.Integer(), nullable=False, server_default="0")
    )

    op.add_column("orders", sa.Column("pickup_code_hash", sa.String(64), nullable=True))
    op.add_column(
        "orders", sa.Column("pickup_code_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "orders",
        sa.Column("pickup_code_attempts", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_column("orders", "pickup_code_attempts")
    op.drop_column("orders", "pickup_code_expires_at")
    op.drop_column("orders", "pickup_code_hash")

    op.drop_column("products", "review_count")
    op.drop_column("products", "average_rating")

    op.drop_index("ix_buyer_search_history_buyer_created", table_name="buyer_search_history")
    op.drop_table("buyer_search_history")

    op.drop_index("ix_product_stock_alerts_product_id", table_name="product_stock_alerts")
    op.drop_index("ix_product_stock_alerts_buyer_id", table_name="product_stock_alerts")
    op.drop_table("product_stock_alerts")

    op.drop_index("ix_product_reviews_buyer_id", table_name="product_reviews")
    op.drop_index("ix_product_reviews_product_id", table_name="product_reviews")
    op.drop_table("product_reviews")

    op.drop_index("ix_stock_reservations_status_expires", table_name="stock_reservations")
    op.drop_index("ix_stock_reservations_status", table_name="stock_reservations")
    op.drop_index("ix_stock_reservations_order_item_id", table_name="stock_reservations")
    op.drop_index("ix_stock_reservations_product_id", table_name="stock_reservations")
    op.drop_table("stock_reservations")

    postgresql.ENUM(name="stock_reservation_status").drop(bind, checkfirst=True)

    # PRODUCT_BACK_IN_STOCK was never used by any row this migration created,
    # so unlike Phase 11's notification_type downgrade there's nothing to
    # UPDATE away first — but the enum-shrink dance (Postgres can't DROP
    # VALUE) still needs the same rebuild-the-type approach.
    original_values = [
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
    ]
    op.execute(
        "UPDATE notifications SET type = 'PAYMENT_SUCCESS' "
        "WHERE type::text = 'PRODUCT_BACK_IN_STOCK'"
    )
    old_notification_type = postgresql.ENUM(*original_values, name="notification_type_old")
    old_notification_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE notifications ALTER COLUMN type "
        "TYPE notification_type_old USING type::text::notification_type_old"
    )
    op.execute("DROP TYPE notification_type")
    op.execute("ALTER TYPE notification_type_old RENAME TO notification_type")

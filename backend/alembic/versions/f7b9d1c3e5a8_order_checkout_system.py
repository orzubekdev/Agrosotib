"""order_checkout_system

Revision ID: f7b9d1c3e5a8
Revises: e5a7c9b1d3f6
Create Date: 2026-08-27 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f7b9d1c3e5a8"
down_revision: str | None = "e5a7c9b1d3f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORDER_GROUP_STATUS_VALUES = [
    "PENDING",
    "PROCESSING",
    "COMPLETED",
    "PARTIALLY_COMPLETED",
    "CANCELLED",
]
CANCELLATION_REASON_VALUES = [
    "CUSTOMER_CHANGED_MIND",
    "FARMER_REQUEST",
    "PRODUCT_UNAVAILABLE",
    "DELIVERY_PROBLEM",
    "PAYMENT_FAILED",
    "TOO_LARGE",
    "FARMER_BUSY",
    "PRICE_ERROR",
    "OTHER",
]

ORIGINAL_ORDER_STATUS_VALUES = [
    "PENDING",
    "CONFIRMED",
    "FARMER_ACCEPTED",
    "DRIVER_SEARCHING",
    "DRIVER_ASSIGNED",
    "DRIVER_ARRIVED",
    "PICKED_UP",
    "IN_TRANSIT",
    "DELIVERED",
    "CANCELLED",
    "COMPLETED",
]
NEW_ORDER_STATUS_VALUES = [
    "PENDING",
    "CONFIRMED",
    "FARMER_ACCEPTED",
    "PREPARING",
    "READY_FOR_PICKUP",
    "DRIVER_SEARCHING",
    "DRIVER_ASSIGNED",
    "DRIVER_ARRIVED",
    "PICKED_UP",
    "IN_TRANSIT",
    "DELIVERED",
    "CANCELLED",
    "COMPLETED",
]

ORIGINAL_NOTIFICATION_TYPE_VALUES = [
    "ORDER_CREATED",
    "ORDER_CONFIRMED",
    "FARMER_ACCEPTED",
    "DRIVER_SEARCHING",
    "DRIVER_ASSIGNED",
    "DRIVER_ARRIVED",
    "ORDER_PICKED_UP",
    "ORDER_IN_TRANSIT",
    "ORDER_DELIVERED",
    "PAYMENT_COMPLETED",
    "NEW_DRIVER_JOB",
]
NEW_NOTIFICATION_TYPE_VALUES = [
    "ORDER_CREATED",
    "ORDER_CONFIRMED",
    "ORDER_CANCELLED",
    "ORDER_READY",
    "NEW_ORDER",
    "FARMER_ACCEPTED",
    "DRIVER_SEARCHING",
    "DRIVER_ASSIGNED",
    "DRIVER_ARRIVED",
    "ORDER_PICKED_UP",
    "ORDER_IN_TRANSIT",
    "ORDER_DELIVERED",
    "PAYMENT_COMPLETED",
    "NEW_DRIVER_JOB",
]


def upgrade() -> None:
    bind = op.get_bind()

    # Widen order_status/notification_type in place (PG12+ allows ADD VALUE
    # inside a transaction as long as the new value isn't used by DML in the
    # same transaction — see d4f6a8c0e2b4 for the same pattern).
    op.execute("ALTER TYPE order_status ADD VALUE IF NOT EXISTS 'PREPARING'")
    op.execute("ALTER TYPE order_status ADD VALUE IF NOT EXISTS 'READY_FOR_PICKUP'")
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'ORDER_CANCELLED'")
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'ORDER_READY'")
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'NEW_ORDER'")

    postgresql.ENUM(*ORDER_GROUP_STATUS_VALUES, name="order_group_status").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*CANCELLATION_REASON_VALUES, name="cancellation_reason").create(
        bind, checkfirst=True
    )

    op.create_table(
        "order_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "buyer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buyer_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("group_number", sa.String(30), nullable=False, unique=True),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("platform_fee", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column(
            "status",
            postgresql.ENUM(
                *ORDER_GROUP_STATUS_VALUES, name="order_group_status", create_type=False
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("idempotency_key", sa.String(255), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("subtotal >= 0", name="subtotal_non_negative"),
        sa.CheckConstraint("delivery_fee >= 0", name="delivery_fee_non_negative"),
        sa.CheckConstraint("platform_fee >= 0", name="platform_fee_non_negative"),
        sa.CheckConstraint("total_amount >= 0", name="total_amount_non_negative"),
        sa.UniqueConstraint(
            "buyer_id", "idempotency_key", name="uq_order_groups_buyer_idempotency"
        ),
    )
    op.create_index("ix_order_groups_buyer_id", "order_groups", ["buyer_id"])
    op.create_index("ix_order_groups_status", "order_groups", ["status"])

    # orders: order_group_id is safe as NOT NULL with no backfill — no
    # checkout endpoint existed before this migration, so the table is
    # guaranteed empty wherever this runs in sequence.
    op.add_column(
        "orders",
        sa.Column(
            "order_group_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("order_groups.id", ondelete="RESTRICT"),
            nullable=False,
        ),
    )
    op.create_index("ix_orders_order_group_id", "orders", ["order_group_id"])

    op.alter_column("orders", "notes", new_column_name="buyer_note")
    op.add_column("orders", sa.Column("farmer_note", sa.Text(), nullable=True))
    op.add_column(
        "orders",
        sa.Column(
            "cancellation_reason",
            postgresql.ENUM(
                *CANCELLATION_REASON_VALUES, name="cancellation_reason", create_type=False
            ),
            nullable=True,
        ),
    )
    op.add_column("orders", sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_column("orders", "completed_at")
    op.drop_column("orders", "cancelled_at")
    op.drop_column("orders", "confirmed_at")
    op.drop_column("orders", "cancellation_reason")
    op.drop_column("orders", "farmer_note")
    op.alter_column("orders", "buyer_note", new_column_name="notes")

    op.drop_index("ix_orders_order_group_id", table_name="orders")
    op.drop_column("orders", "order_group_id")

    op.drop_index("ix_order_groups_status", table_name="order_groups")
    op.drop_index("ix_order_groups_buyer_id", table_name="order_groups")
    op.drop_table("order_groups")

    postgresql.ENUM(name="cancellation_reason").drop(bind, checkfirst=True)
    postgresql.ENUM(name="order_group_status").drop(bind, checkfirst=True)

    # Postgres has no ALTER TYPE ... DROP VALUE — shrink notification_type and
    # order_status back to their original value sets by swapping in freshly
    # created types. Any row using a value being removed is remapped first
    # so the USING cast can't fail (same pattern as d4f6a8c0e2b4).
    op.execute(
        "UPDATE notifications SET type = 'ORDER_CONFIRMED' "
        "WHERE type IN ('ORDER_CANCELLED', 'ORDER_READY', 'NEW_ORDER')"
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

    op.execute(
        "UPDATE orders SET status = 'FARMER_ACCEPTED' "
        "WHERE status IN ('PREPARING', 'READY_FOR_PICKUP')"
    )
    op.execute(
        "UPDATE order_status_history SET old_status = 'FARMER_ACCEPTED' "
        "WHERE old_status IN ('PREPARING', 'READY_FOR_PICKUP')"
    )
    op.execute(
        "UPDATE order_status_history SET new_status = 'FARMER_ACCEPTED' "
        "WHERE new_status IN ('PREPARING', 'READY_FOR_PICKUP')"
    )
    old_order_status = postgresql.ENUM(*ORIGINAL_ORDER_STATUS_VALUES, name="order_status_old")
    old_order_status.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE orders ALTER COLUMN status "
        "TYPE order_status_old USING status::text::order_status_old"
    )
    op.execute(
        "ALTER TABLE order_status_history ALTER COLUMN old_status "
        "TYPE order_status_old USING old_status::text::order_status_old"
    )
    op.execute(
        "ALTER TABLE order_status_history ALTER COLUMN new_status "
        "TYPE order_status_old USING new_status::text::order_status_old"
    )
    op.execute("DROP TYPE order_status")
    op.execute("ALTER TYPE order_status_old RENAME TO order_status")

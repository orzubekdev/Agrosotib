"""driver_marketplace_smart_dispatch

Revision ID: f4a6c8b0d2e4
Revises: e2f4a6c8b0d2
Create Date: 2026-08-30 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f4a6c8b0d2e4"
down_revision: str | None = "e2f4a6c8b0d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ASSIGNMENT_TYPE_VALUES = ["AUTO_DISPATCH", "DRIVER_ACCEPT", "ADMIN_ASSIGN", "REASSIGNMENT"]
COMPLAINT_CATEGORY_VALUES = ["LATE", "RUDE_BEHAVIOR", "DAMAGE", "WRONG_DELIVERY", "OTHER"]
NEW_NOTIFICATION_TYPE_VALUES_ADDED = ["NEW_CHAT_MESSAGE", "NO_DRIVER_AVAILABLE"]
NEW_DELIVERY_REQUEST_STATUS_VALUES_ADDED = ["FAILED"]


def upgrade() -> None:
    bind = op.get_bind()

    for value in NEW_NOTIFICATION_TYPE_VALUES_ADDED:
        op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{value}'")
    for value in NEW_DELIVERY_REQUEST_STATUS_VALUES_ADDED:
        op.execute(f"ALTER TYPE delivery_request_status ADD VALUE IF NOT EXISTS '{value}'")

    assignment_type = postgresql.ENUM(*ASSIGNMENT_TYPE_VALUES, name="assignment_type")
    assignment_type.create(bind, checkfirst=True)
    complaint_category = postgresql.ENUM(*COMPLAINT_CATEGORY_VALUES, name="complaint_category")
    complaint_category.create(bind, checkfirst=True)

    # --- driver_cooldowns --------------------------------------------------
    op.create_table(
        "driver_cooldowns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(50), nullable=False),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_driver_cooldowns_driver_expires", "driver_cooldowns", ["driver_id", "expires_at"]
    )

    # --- delivery_messages ---------------------------------------------------
    op.create_table(
        "delivery_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "delivery_request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("delivery_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_delivery_messages_delivery_request_created",
        "delivery_messages",
        ["delivery_request_id", "created_at"],
    )

    # --- existing tables: additive columns --------------------------------
    op.add_column("driver_locations", sa.Column("accuracy", sa.Numeric(6, 2), nullable=True))

    op.add_column("driver_offers", sa.Column("driver_earning", sa.Numeric(12, 2), nullable=True))
    op.add_column(
        "driver_offers",
        sa.Column("estimated_arrival_minutes", sa.Numeric(6, 1), nullable=True),
    )

    op.add_column(
        "driver_assignments",
        sa.Column(
            "assignment_type",
            postgresql.ENUM(*ASSIGNMENT_TYPE_VALUES, name="assignment_type", create_type=False),
            nullable=False,
            server_default="DRIVER_ACCEPT",
        ),
    )
    op.add_column("driver_assignments", sa.Column("idempotency_key", sa.String(255), nullable=True))
    op.create_index(
        "uq_driver_assignments_driver_idempotency",
        "driver_assignments",
        ["driver_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.add_column(
        "complaints",
        sa.Column(
            "category",
            postgresql.ENUM(
                *COMPLAINT_CATEGORY_VALUES, name="complaint_category", create_type=False
            ),
            nullable=True,
        ),
    )


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_column("complaints", "category")

    op.drop_index("uq_driver_assignments_driver_idempotency", table_name="driver_assignments")
    op.drop_column("driver_assignments", "idempotency_key")
    op.drop_column("driver_assignments", "assignment_type")

    op.drop_column("driver_offers", "estimated_arrival_minutes")
    op.drop_column("driver_offers", "driver_earning")

    op.drop_column("driver_locations", "accuracy")

    op.drop_index("ix_delivery_messages_delivery_request_created", table_name="delivery_messages")
    op.drop_table("delivery_messages")

    op.drop_index("ix_driver_cooldowns_driver_expires", table_name="driver_cooldowns")
    op.drop_table("driver_cooldowns")

    postgresql.ENUM(name="complaint_category").drop(bind, checkfirst=True)
    postgresql.ENUM(name="assignment_type").drop(bind, checkfirst=True)

    # delivery_request_status: FAILED never had rows written by this
    # migration itself, but a row created after upgrade could already use it
    # by the time someone downgrades — remap defensively, same pattern as
    # every other enum-shrink in this project.
    op.execute("UPDATE delivery_requests SET status = 'CANCELLED' WHERE status::text = 'FAILED'")
    original_delivery_request_status_values = [
        "SEARCHING",
        "ASSIGNED",
        "DRIVER_ARRIVED",
        "PICKED_UP",
        "IN_TRANSIT",
        "DELIVERED",
        "CANCELLED",
    ]
    old_delivery_request_status = postgresql.ENUM(
        *original_delivery_request_status_values, name="delivery_request_status_old"
    )
    old_delivery_request_status.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE delivery_requests ALTER COLUMN status "
        "TYPE delivery_request_status_old USING status::text::delivery_request_status_old"
    )
    op.execute("DROP TYPE delivery_request_status")
    op.execute("ALTER TYPE delivery_request_status_old RENAME TO delivery_request_status")

    op.execute(
        "UPDATE notifications SET type = 'PAYMENT_SUCCESS' "
        "WHERE type::text IN ('NEW_CHAT_MESSAGE', 'NO_DRIVER_AVAILABLE')"
    )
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
    ]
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

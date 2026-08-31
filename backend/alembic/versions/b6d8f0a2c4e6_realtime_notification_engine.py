"""realtime_notification_engine

Revision ID: b6d8f0a2c4e6
Revises: a4c6e8b0d2f4
Create Date: 2026-08-28 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "b6d8f0a2c4e6"
down_revision: str | None = "a4c6e8b0d2f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORIGINAL_NOTIFICATION_TYPE_VALUES = [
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
NEW_NOTIFICATION_TYPE_VALUES_ADDED = [
    "ORDER_COMPLETED",
    "PAYMENT_SUCCESS",
    "PAYMENT_FAILED",
    "JOB_CANCELLED",
    "JOB_UPDATED",
    "DELIVERY_REMINDER",
    "DELIVERY_DELAY_WARNING",
]
NEW_NOTIFICATION_TYPE_VALUES = [
    *ORIGINAL_NOTIFICATION_TYPE_VALUES,
    *NEW_NOTIFICATION_TYPE_VALUES_ADDED,
]

OUTBOX_STATUS_VALUES = ["PENDING", "PROCESSING", "PROCESSED", "FAILED"]
DEVICE_PLATFORM_VALUES = ["WEB", "ANDROID", "IOS"]


def upgrade() -> None:
    bind = op.get_bind()

    for value in NEW_NOTIFICATION_TYPE_VALUES_ADDED:
        op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{value}'")

    outbox_status = postgresql.ENUM(*OUTBOX_STATUS_VALUES, name="outbox_status")
    outbox_status.create(bind, checkfirst=True)
    device_platform = postgresql.ENUM(*DEVICE_PLATFORM_VALUES, name="device_platform")
    device_platform.create(bind, checkfirst=True)

    op.create_table(
        "outbox_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("aggregate_type", sa.String(50), nullable=False),
        sa.Column("aggregate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(*OUTBOX_STATUS_VALUES, name="outbox_status", create_type=False),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(500), nullable=True),
    )
    op.create_index("ix_outbox_events_event_type", "outbox_events", ["event_type"])
    op.create_index("ix_outbox_events_aggregate_id", "outbox_events", ["aggregate_id"])
    op.create_index(
        "ix_outbox_events_status_available_at", "outbox_events", ["status", "available_at"]
    )

    op.create_table(
        "order_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_order_events_order_id", "order_events", ["order_id"])
    op.create_index(
        "ix_order_events_order_id_created_at", "order_events", ["order_id", "created_at"]
    )

    op.create_table(
        "notification_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("in_app", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("push", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sms", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("email", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("telegram", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "user_devices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("device_token", sa.String(255), nullable=False),
        sa.Column(
            "platform",
            postgresql.ENUM(*DEVICE_PLATFORM_VALUES, name="device_platform", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", "device_token", name="uq_user_devices_token"),
    )
    op.create_index("ix_user_devices_user_id", "user_devices", ["user_id"])

    op.create_table(
        "driver_location_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "delivery_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("delivery_requests.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("location", Geography(geometry_type="POINT", srid=4326), nullable=False),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=False),
        sa.Column("speed", sa.Numeric(6, 2), nullable=True),
        sa.Column("heading", sa.Numeric(5, 2), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_driver_location_history_recorded_at", "driver_location_history", ["recorded_at"]
    )
    op.create_index(
        "ix_driver_location_history_driver_recorded",
        "driver_location_history",
        ["driver_id", "recorded_at"],
    )
    op.create_index(
        "ix_driver_location_history_delivery_recorded",
        "driver_location_history",
        ["delivery_id", "recorded_at"],
    )
    op.create_index(
        "ix_driver_location_history_location",
        "driver_location_history",
        ["location"],
        postgresql_using="gist",
    )


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_driver_location_history_location", table_name="driver_location_history")
    op.drop_index(
        "ix_driver_location_history_delivery_recorded", table_name="driver_location_history"
    )
    op.drop_index(
        "ix_driver_location_history_driver_recorded", table_name="driver_location_history"
    )
    op.drop_index("ix_driver_location_history_recorded_at", table_name="driver_location_history")
    op.drop_table("driver_location_history")

    op.drop_index("ix_user_devices_user_id", table_name="user_devices")
    op.drop_table("user_devices")

    op.drop_table("notification_preferences")

    op.drop_index("ix_order_events_order_id_created_at", table_name="order_events")
    op.drop_index("ix_order_events_order_id", table_name="order_events")
    op.drop_table("order_events")

    op.drop_index("ix_outbox_events_status_available_at", table_name="outbox_events")
    op.drop_index("ix_outbox_events_aggregate_id", table_name="outbox_events")
    op.drop_index("ix_outbox_events_event_type", table_name="outbox_events")
    op.drop_table("outbox_events")

    postgresql.ENUM(name="device_platform").drop(bind, checkfirst=True)
    postgresql.ENUM(name="outbox_status").drop(bind, checkfirst=True)

    # Postgres has no ALTER TYPE ... DROP VALUE — shrink notification_type
    # back to its original values via a freshly-created type, same pattern as
    # every other enum-narrowing downgrade in this project.
    op.execute(
        "UPDATE notifications SET type = 'ORDER_CANCELLED' "
        "WHERE type::text IN ('JOB_CANCELLED', 'JOB_UPDATED', 'DELIVERY_REMINDER', "
        "'DELIVERY_DELAY_WARNING')"
    )
    op.execute(
        "UPDATE notifications SET type = 'ORDER_DELIVERED' WHERE type::text = 'ORDER_COMPLETED'"
    )
    op.execute(
        "UPDATE notifications SET type = 'PAYMENT_COMPLETED' "
        "WHERE type::text IN ('PAYMENT_SUCCESS', 'PAYMENT_FAILED')"
    )
    old_type = postgresql.ENUM(*ORIGINAL_NOTIFICATION_TYPE_VALUES, name="notification_type_old")
    old_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE notifications ALTER COLUMN type "
        "TYPE notification_type_old USING type::text::notification_type_old"
    )
    op.execute("DROP TYPE notification_type")
    op.execute("ALTER TYPE notification_type_old RENAME TO notification_type")

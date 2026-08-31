"""driver_logistics_engine

Revision ID: a4c6e8b0d2f4
Revises: f7b9d1c3e5a8
Create Date: 2026-08-28 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a4c6e8b0d2f4"
down_revision: str | None = "f7b9d1c3e5a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DRIVER_CANCELLATION_REASON_VALUES = [
    "VEHICLE_PROBLEM",
    "EMERGENCY",
    "WRONG_CARGO",
    "CUSTOMER_UNAVAILABLE",
    "OTHER",
]
ORIGINAL_DRIVER_OFFER_STATUS_VALUES = ["SENT", "ACCEPTED", "REJECTED", "EXPIRED"]
NEW_DRIVER_OFFER_STATUS_VALUES = [*ORIGINAL_DRIVER_OFFER_STATUS_VALUES, "CANCELLED"]


def upgrade() -> None:
    bind = op.get_bind()

    op.execute("ALTER TYPE driver_offer_status ADD VALUE IF NOT EXISTS 'CANCELLED'")

    postgresql.ENUM(*DRIVER_CANCELLATION_REASON_VALUES, name="driver_cancellation_reason").create(
        bind, checkfirst=True
    )

    # driver_assignments: a delivery request can now go through more than one
    # assignment over its lifetime (a driver cancels -> request goes back to
    # SEARCHING -> a different driver gets assigned) — spec §26/§51. The
    # Phase 2 one-row-per-request unique constraint no longer holds.
    op.drop_constraint(
        "uq_driver_assignments_delivery_request", "driver_assignments", type_="unique"
    )
    op.create_index(
        "ix_driver_assignments_delivery_request_id", "driver_assignments", ["delivery_request_id"]
    )
    op.add_column(
        "driver_assignments",
        sa.Column(
            "cancellation_reason",
            postgresql.ENUM(
                *DRIVER_CANCELLATION_REASON_VALUES,
                name="driver_cancellation_reason",
                create_type=False,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "driver_assignments", sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "driver_assignments", sa.Column("picked_up_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.create_index(
        "ix_driver_profiles_verification_status", "driver_profiles", ["verification_status"]
    )
    op.create_index("ix_vehicles_driver_id", "vehicles", ["driver_id"])
    op.create_index("ix_vehicles_is_active", "vehicles", ["is_active"])
    op.create_index("ix_vehicles_vehicle_type", "vehicles", ["vehicle_type"])
    op.create_index("ix_driver_locations_driver_id", "driver_locations", ["driver_id"])

    op.add_column(
        "delivery_requests", sa.Column("delivery_code_hash", sa.String(64), nullable=True)
    )
    op.add_column(
        "delivery_requests",
        sa.Column("delivery_code_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "delivery_requests",
        sa.Column("delivery_code_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "delivery_requests",
        sa.Column("search_attempts", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_column("delivery_requests", "search_attempts")
    op.drop_column("delivery_requests", "delivery_code_attempts")
    op.drop_column("delivery_requests", "delivery_code_expires_at")
    op.drop_column("delivery_requests", "delivery_code_hash")

    op.drop_index("ix_driver_locations_driver_id", table_name="driver_locations")
    op.drop_index("ix_vehicles_vehicle_type", table_name="vehicles")
    op.drop_index("ix_vehicles_is_active", table_name="vehicles")
    op.drop_index("ix_vehicles_driver_id", table_name="vehicles")
    op.drop_index("ix_driver_profiles_verification_status", table_name="driver_profiles")

    op.drop_column("driver_assignments", "picked_up_at")
    op.drop_column("driver_assignments", "arrived_at")
    op.drop_column("driver_assignments", "cancellation_reason")
    op.drop_index("ix_driver_assignments_delivery_request_id", table_name="driver_assignments")
    # Restoring the original 1-row-per-request unique constraint would fail
    # if reassignment ever produced more than one row for the same request —
    # remove any extra rows first, keeping only the most recent per request.
    op.execute(
        "DELETE FROM driver_assignments a USING driver_assignments b "
        "WHERE a.delivery_request_id = b.delivery_request_id "
        "AND a.assigned_at < b.assigned_at"
    )
    op.create_unique_constraint(
        "uq_driver_assignments_delivery_request", "driver_assignments", ["delivery_request_id"]
    )

    postgresql.ENUM(name="driver_cancellation_reason").drop(bind, checkfirst=True)

    # Postgres has no ALTER TYPE ... DROP VALUE — shrink driver_offer_status
    # back to its original 4 values via a freshly-created type, same pattern
    # as every other enum-narrowing downgrade in this project.
    op.execute("UPDATE driver_offers SET status = 'EXPIRED' WHERE status = 'CANCELLED'")
    old_type = postgresql.ENUM(*ORIGINAL_DRIVER_OFFER_STATUS_VALUES, name="driver_offer_status_old")
    old_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE driver_offers ALTER COLUMN status "
        "TYPE driver_offer_status_old USING status::text::driver_offer_status_old"
    )
    op.execute("DROP TYPE driver_offer_status")
    op.execute("ALTER TYPE driver_offer_status_old RENAME TO driver_offer_status")

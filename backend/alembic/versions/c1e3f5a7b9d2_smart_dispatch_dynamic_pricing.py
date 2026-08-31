"""smart_dispatch_dynamic_pricing

Revision ID: c1e3f5a7b9d2
Revises: b0d2f4a6c8e1
Create Date: 2026-08-30 00:00:00

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c1e3f5a7b9d2"
down_revision: str | None = "b0d2f4a6c8e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GPS_ANOMALY_TYPE_VALUES = ["IMPOSSIBLE_SPEED", "LOCATION_JUMP", "FAKE_STATIONARY", "OTHER"]

# Full delivery_request_status/rejection_reason enums as they existed
# immediately before this migration (Phase 15's b0d2f4a6c8e1 state) —
# needed for the downgrade rebuild.
DELIVERY_REQUEST_STATUS_VALUES_BEFORE = [
    "SEARCHING",
    "ASSIGNED",
    "DRIVER_ARRIVED",
    "PICKED_UP",
    "IN_TRANSIT",
    "DELIVERED",
    "CANCELLED",
    "FAILED",
]
REJECTION_REASON_VALUES_BEFORE = [
    "LOW_PRICE",
    "TOO_FAR",
    "HEAVY_CARGO",
    "BUSY",
    "WRONG_ROUTE",
    "OTHER",
]

# VehicleType as of this migration — needed only to describe the
# already-existing `vehicle_type` enum to SQLAlchemy for the new
# pricing_rules.vehicle_type column (create_type=False, never re-created).
VEHICLE_TYPE_VALUES = ["CAR", "MINIVAN", "VAN", "TRUCK", "REFRIGERATED_TRUCK", "OTHER"]

NEW_PERMISSION_CODES = {
    "dispatch.manage": "Operate the live dispatch panel — retry/assign/cancel, view dispatch logs",
    "pricing.manage": "Manage pricing rules, surge rules, and run the price/dispatch simulators",
}


def upgrade() -> None:
    bind = op.get_bind()

    op.execute("ALTER TYPE delivery_request_status ADD VALUE IF NOT EXISTS 'OFFER_SENT'")
    op.execute("ALTER TYPE rejection_reason ADD VALUE IF NOT EXISTS 'WRONG_VEHICLE'")

    gps_anomaly_type = postgresql.ENUM(*GPS_ANOMALY_TYPE_VALUES, name="gps_anomaly_type")
    gps_anomaly_type.create(bind, checkfirst=True)

    # --- delivery_requests / driver_offers: new columns --------------------
    op.add_column("delivery_requests", sa.Column("time_fee", sa.Numeric(12, 2), nullable=True))
    op.add_column("delivery_requests", sa.Column("demand_fee", sa.Numeric(12, 2), nullable=True))
    op.add_column("delivery_requests", sa.Column("discount", sa.Numeric(12, 2), nullable=True))
    op.add_column(
        "delivery_requests",
        sa.Column("pricing_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "driver_offers", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True)
    )

    # --- pricing_rules / surge_rules ----------------------------------------
    op.create_table(
        "pricing_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column(
            "vehicle_type",
            postgresql.ENUM(*VEHICLE_TYPE_VALUES, name="vehicle_type", create_type=False),
            nullable=True,
        ),
        sa.Column("min_weight", sa.Numeric(10, 2), nullable=True),
        sa.Column("max_weight", sa.Numeric(10, 2), nullable=True),
        sa.Column("base_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("per_km_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("weight_fee", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("time_multiplier", sa.Numeric(5, 2), nullable=False, server_default="1.0"),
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

    op.create_table(
        "surge_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("min_demand_supply_ratio", sa.Numeric(6, 2), nullable=False),
        sa.Column("max_demand_supply_ratio", sa.Numeric(6, 2), nullable=True),
        sa.Column("multiplier", sa.Numeric(4, 2), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    # --- dispatch_logs -------------------------------------------------------
    op.create_table(
        "dispatch_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "delivery_request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("delivery_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("score", sa.Numeric(6, 2), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_dispatch_logs_delivery_request_id", "dispatch_logs", ["delivery_request_id"]
    )
    op.create_index("ix_dispatch_logs_driver_id", "dispatch_logs", ["driver_id"])
    op.create_index("ix_dispatch_logs_action", "dispatch_logs", ["action"])
    op.create_index("ix_dispatch_logs_created_at", "dispatch_logs", ["created_at"])

    # --- gps_anomalies -------------------------------------------------------
    op.create_table(
        "gps_anomalies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "anomaly_type",
            postgresql.ENUM(*GPS_ANOMALY_TYPE_VALUES, name="gps_anomaly_type", create_type=False),
            nullable=False,
        ),
        sa.Column("detail_value", sa.Numeric(10, 2), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column(
            "detected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_gps_anomalies_driver_id", "gps_anomalies", ["driver_id"])
    op.create_index("ix_gps_anomalies_detected_at", "gps_anomalies", ["detected_at"])

    # --- seed: new RBAC permission codes (spec §17) -------------------------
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

    # Grant to SUPER_ADMIN/ADMIN (automatic per app/core/permissions.py's
    # _ALL/_ADMIN sets) and LOGISTICS_MANAGER. INSERT...SELECT against
    # admin_roles.name rather than a Python-side fetch, so this still
    # generates correctly under offline `--sql` (see Phase 15's identical
    # pattern, migration b0d2f4a6c8e1).
    for role_name in ("SUPER_ADMIN", "ADMIN", "LOGISTICS_MANAGER"):
        for permission_id in new_permission_ids.values():
            op.execute(
                f"INSERT INTO role_permissions (admin_role_id, permission_id) "
                f"SELECT id, '{permission_id}' FROM admin_roles WHERE name = '{role_name}'"
            )


def downgrade() -> None:
    bind = op.get_bind()

    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code IN ('dispatch.manage','pricing.manage'))"
    )
    op.execute("DELETE FROM permissions WHERE code IN ('dispatch.manage','pricing.manage')")

    op.drop_index("ix_gps_anomalies_detected_at", table_name="gps_anomalies")
    op.drop_index("ix_gps_anomalies_driver_id", table_name="gps_anomalies")
    op.drop_table("gps_anomalies")

    op.drop_index("ix_dispatch_logs_created_at", table_name="dispatch_logs")
    op.drop_index("ix_dispatch_logs_action", table_name="dispatch_logs")
    op.drop_index("ix_dispatch_logs_driver_id", table_name="dispatch_logs")
    op.drop_index("ix_dispatch_logs_delivery_request_id", table_name="dispatch_logs")
    op.drop_table("dispatch_logs")

    op.drop_table("surge_rules")
    op.drop_table("pricing_rules")

    op.drop_column("driver_offers", "expires_at")
    op.drop_column("delivery_requests", "pricing_version")
    op.drop_column("delivery_requests", "discount")
    op.drop_column("delivery_requests", "demand_fee")
    op.drop_column("delivery_requests", "time_fee")

    postgresql.ENUM(name="gps_anomaly_type").drop(bind, checkfirst=True)

    # --- rebuild delivery_request_status without OFFER_SENT (no native
    # DROP VALUE) — any live OFFER_SENT rows revert to SEARCHING, the
    # state they'd have been in one migration ago. ------------------------
    op.execute(
        "UPDATE delivery_requests SET status = 'SEARCHING' WHERE status::text = 'OFFER_SENT'"
    )
    old_delivery_request_status = postgresql.ENUM(
        *DELIVERY_REQUEST_STATUS_VALUES_BEFORE, name="delivery_request_status_old"
    )
    old_delivery_request_status.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE delivery_requests ALTER COLUMN status "
        "TYPE delivery_request_status_old USING status::text::delivery_request_status_old"
    )
    op.execute("DROP TYPE delivery_request_status")
    op.execute("ALTER TYPE delivery_request_status_old RENAME TO delivery_request_status")

    # --- rebuild rejection_reason without WRONG_VEHICLE -------------------
    op.execute(
        "UPDATE driver_offers SET rejection_reason = 'OTHER' "
        "WHERE rejection_reason::text = 'WRONG_VEHICLE'"
    )
    old_rejection_reason = postgresql.ENUM(
        *REJECTION_REASON_VALUES_BEFORE, name="rejection_reason_old"
    )
    old_rejection_reason.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE driver_offers ALTER COLUMN rejection_reason "
        "TYPE rejection_reason_old USING rejection_reason::text::rejection_reason_old"
    )
    op.execute("DROP TYPE rejection_reason")
    op.execute("ALTER TYPE rejection_reason_old RENAME TO rejection_reason")

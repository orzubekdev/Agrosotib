"""farmer_module

Revision ID: c3e5f7a9d1b3
Revises: b2d4f6a8c0e2
Create Date: 2026-08-27 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3e5f7a9d1b3"
down_revision: str | None = "b2d4f6a8c0e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FARMER_STATUS_VALUES = ["ACTIVE", "SUSPENDED"]


def upgrade() -> None:
    bind = op.get_bind()

    postgresql.ENUM(*FARMER_STATUS_VALUES, name="farmer_status").create(bind, checkfirst=True)

    op.add_column(
        "farmer_profiles",
        sa.Column(
            "status",
            postgresql.ENUM(*FARMER_STATUS_VALUES, name="farmer_status", create_type=False),
            nullable=False,
            server_default="ACTIVE",
        ),
    )
    op.create_index("ix_farmer_profiles_status", "farmer_profiles", ["status"])
    op.create_index(
        "ix_farmer_profiles_verification_status", "farmer_profiles", ["verification_status"]
    )
    op.create_index("ix_farmer_profiles_created_at", "farmer_profiles", ["created_at"])
    # pg_trgm (enabled in the initial migration) powers fast ILIKE '%...%' search
    # over business_name for the admin farmer list (docs spec §19/§33).
    op.execute(
        "CREATE INDEX ix_farmer_profiles_business_name_trgm "
        "ON farmer_profiles USING gin (business_name gin_trgm_ops)"
    )

    op.add_column("farms", sa.Column("latitude", sa.Numeric(9, 6)))
    op.add_column("farms", sa.Column("longitude", sa.Numeric(9, 6)))
    op.add_column(
        "farms",
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_farms_farmer_id", "farms", ["farmer_id"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_farms_farmer_id", table_name="farms")
    op.drop_column("farms", "is_active")
    op.drop_column("farms", "longitude")
    op.drop_column("farms", "latitude")

    op.execute("DROP INDEX IF EXISTS ix_farmer_profiles_business_name_trgm")
    op.drop_index("ix_farmer_profiles_created_at", table_name="farmer_profiles")
    op.drop_index("ix_farmer_profiles_verification_status", table_name="farmer_profiles")
    op.drop_index("ix_farmer_profiles_status", table_name="farmer_profiles")
    op.drop_column("farmer_profiles", "status")

    postgresql.ENUM(name="farmer_status").drop(bind, checkfirst=True)

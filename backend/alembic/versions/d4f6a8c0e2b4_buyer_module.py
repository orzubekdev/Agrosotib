"""buyer_module

Revision ID: d4f6a8c0e2b4
Revises: c3e5f7a9d1b3
Create Date: 2026-08-27 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4f6a8c0e2b4"
down_revision: str | None = "c3e5f7a9d1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BUYER_STATUS_VALUES = ["ACTIVE", "SUSPENDED"]
ORIGINAL_BUSINESS_TYPE_VALUES = ["RESTAURANT", "SHOP", "SUPERMARKET", "CAFE", "OTHER"]
NEW_BUSINESS_TYPE_VALUES = [*ORIGINAL_BUSINESS_TYPE_VALUES[:-1], "HOTEL", "CANTEEN", "OTHER"]


def upgrade() -> None:
    bind = op.get_bind()

    # Postgres allows adding enum values inside a transaction (PG12+) as long
    # as they aren't *used* in the same transaction — we're only widening the
    # type here, no DML references the new values yet.
    op.execute("ALTER TYPE business_type ADD VALUE IF NOT EXISTS 'HOTEL'")
    op.execute("ALTER TYPE business_type ADD VALUE IF NOT EXISTS 'CANTEEN'")

    postgresql.ENUM(*BUYER_STATUS_VALUES, name="buyer_status").create(bind, checkfirst=True)
    op.add_column(
        "buyer_profiles",
        sa.Column(
            "status",
            postgresql.ENUM(*BUYER_STATUS_VALUES, name="buyer_status", create_type=False),
            nullable=False,
            server_default="ACTIVE",
        ),
    )
    op.create_index("ix_buyer_profiles_status", "buyer_profiles", ["status"])
    op.create_index("ix_buyer_profiles_business_type", "buyer_profiles", ["business_type"])
    op.create_index("ix_buyer_profiles_created_at", "buyer_profiles", ["created_at"])
    op.execute(
        "CREATE INDEX ix_buyer_profiles_company_name_trgm "
        "ON buyer_profiles USING gin (company_name gin_trgm_ops)"
    )

    op.add_column(
        "addresses", sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.create_index("ix_addresses_user_id", "addresses", ["user_id"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_index("ix_addresses_user_id", table_name="addresses")
    op.drop_column("addresses", "is_default")

    op.execute("DROP INDEX IF EXISTS ix_buyer_profiles_company_name_trgm")
    op.drop_index("ix_buyer_profiles_created_at", table_name="buyer_profiles")
    op.drop_index("ix_buyer_profiles_business_type", table_name="buyer_profiles")
    op.drop_index("ix_buyer_profiles_status", table_name="buyer_profiles")
    op.drop_column("buyer_profiles", "status")
    postgresql.ENUM(name="buyer_status").drop(bind, checkfirst=True)

    # Postgres has no ALTER TYPE ... DROP VALUE — shrink business_type back to
    # its original 5 values by swapping in a freshly-created type. Any row
    # using HOTEL/CANTEEN is remapped to OTHER first so the USING cast can't fail.
    op.execute(
        "UPDATE buyer_profiles SET business_type = 'OTHER' "
        "WHERE business_type IN ('HOTEL', 'CANTEEN')"
    )
    old_type = postgresql.ENUM(*ORIGINAL_BUSINESS_TYPE_VALUES, name="business_type_old")
    old_type.create(bind, checkfirst=True)
    op.execute(
        "ALTER TABLE buyer_profiles ALTER COLUMN business_type "
        "TYPE business_type_old USING business_type::text::business_type_old"
    )
    op.execute("DROP TYPE business_type")
    op.execute("ALTER TYPE business_type_old RENAME TO business_type")

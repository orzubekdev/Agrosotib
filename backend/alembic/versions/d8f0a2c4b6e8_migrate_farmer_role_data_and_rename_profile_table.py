"""migrate_farmer_role_data_and_rename_profile_table

Phase 23 (farmer -> seller domain migration), step 2 of 4. Runs in its own
transaction, after c7e9f1a3b5d7 has committed the new SELLER enum value, so
it's safe to use SELLER in DML here.

Two changes, both non-destructive:

1. `UPDATE users SET role = 'SELLER' WHERE role = 'FARMER'` — every existing
   FARMER account becomes a SELLER account. No row is deleted, no other
   column touched; the user keeps their id, phone, password, sessions, and
   every related row (their farmer_profiles/seller_profiles row, their
   products, their orders) untouched, since none of those reference the role
   value directly.

2. `ALTER TABLE farmer_profiles RENAME TO seller_profiles` — a Postgres
   table rename is a metadata-only operation: no rows are copied or
   touched, and every foreign key that already points at this table (from
   products, orders, farms, farmer_documents, farmer_daily_metrics,
   favorites, rfqs, product_bulk_import_jobs) keeps working automatically,
   since Postgres tracks FK targets by OID, not by name. Indexes and
   constraints on the table keep their original ix_farmer_profiles_*/
   farmer_profiles_*-prefixed names — renaming those too is purely
   cosmetic and was left alone to keep this migration minimal (see
   docs/PHASE_23_FARMER_TO_SELLER.md).

Revision ID: d8f0a2c4b6e8
Revises: c7e9f1a3b5d7
Create Date: 2026-09-02 00:00:01

"""

from collections.abc import Sequence

from alembic import op

revision: str = "d8f0a2c4b6e8"
down_revision: str | None = "c7e9f1a3b5d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE users SET role = 'SELLER' WHERE role = 'FARMER'")
    op.execute("ALTER TABLE farmer_profiles RENAME TO seller_profiles")


def downgrade() -> None:
    op.execute("ALTER TABLE seller_profiles RENAME TO farmer_profiles")
    op.execute("UPDATE users SET role = 'FARMER' WHERE role = 'SELLER'")

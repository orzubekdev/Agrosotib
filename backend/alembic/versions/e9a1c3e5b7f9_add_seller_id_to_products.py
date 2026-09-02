"""add_seller_id_to_products

Phase 23 (farmer -> seller domain migration), step 3 of 4. Adds
`products.seller_id` alongside the existing `products.farmer_id` — the
"add new column, backfill, add FK/index, only remove the legacy column once
proven safe" strategy from the phase brief, applied to product ownership
specifically (product_bulk_import_jobs/farms/farmer_documents/
farmer_daily_metrics/favorites/rfqs keep their farmer_id column unchanged in
this phase — see docs/PHASE_23_FARMER_TO_SELLER.md for why only
products/orders got the new column here).

`farmer_id` is NOT dropped, NOT renamed, and keeps its own FK/index exactly
as before — every existing row, and every one of the ~50 backend call sites
that already read `Product.farmer_id`/`Product.farmer`, keeps working
unchanged. `seller_id` is a plain, fully-populated, NOT NULL, indexed,
FK-constrained column from the moment this migration finishes; the ORM
(app/services/product_service.py's `create()`) writes both columns for every
new product going forward, so the two never drift apart.

Revision ID: e9a1c3e5b7f9
Revises: d8f0a2c4b6e8
Create Date: 2026-09-02 00:00:02

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e9a1c3e5b7f9"
down_revision: str | None = "d8f0a2c4b6e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("products", sa.Column("seller_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.execute("UPDATE products SET seller_id = farmer_id")
    op.create_foreign_key(
        "fk_products_seller_id_seller_profiles",
        "products",
        "seller_profiles",
        ["seller_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_products_seller_id", "products", ["seller_id"])
    op.alter_column("products", "seller_id", nullable=False)


def downgrade() -> None:
    op.drop_index("ix_products_seller_id", table_name="products")
    op.drop_constraint("fk_products_seller_id_seller_profiles", "products", type_="foreignkey")
    op.drop_column("products", "seller_id")

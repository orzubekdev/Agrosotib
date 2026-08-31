"""product_marketplace

Revision ID: e5a7c9b1d3f6
Revises: d4f6a8c0e2b4
Create Date: 2026-08-27 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5a7c9b1d3f6"
down_revision: str | None = "d4f6a8c0e2b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "products", sa.Column("view_count", sa.Integer, nullable=False, server_default="0")
    )

    # Generated column — Postgres (re)computes it on every INSERT/UPDATE, no
    # application code has to keep it in sync. 'simple' text search config
    # (no stemming) so the expression is IMMUTABLE, as generated columns require.
    op.execute(
        "ALTER TABLE products ADD COLUMN search_vector tsvector "
        "GENERATED ALWAYS AS (to_tsvector('simple', coalesce(name, '') || ' ' || coalesce(description, ''))) STORED"
    )
    op.execute("CREATE INDEX ix_products_search_vector ON products USING gin (search_vector)")

    op.create_index("ix_products_price", "products", ["price"])
    op.create_index("ix_products_created_at", "products", ["created_at"])
    op.create_index("ix_products_harvest_date", "products", ["harvest_date"])
    op.create_index("ix_cart_items_product_id", "cart_items", ["product_id"])


def downgrade() -> None:
    op.drop_index("ix_cart_items_product_id", table_name="cart_items")
    op.drop_index("ix_products_harvest_date", table_name="products")
    op.drop_index("ix_products_created_at", table_name="products")
    op.drop_index("ix_products_price", table_name="products")
    op.execute("DROP INDEX IF EXISTS ix_products_search_vector")
    op.drop_column("products", "search_vector")
    op.drop_column("products", "view_count")

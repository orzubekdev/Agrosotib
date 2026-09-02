"""add_product_attributes_jsonb

Phase 24 (universal product attributes). Adds a single nullable JSONB
column, `products.attributes`, so a listing can carry category-specific
specs (brand/RAM/storage for electronics, material/size/color for
clothing, grade/weight for construction materials, ...) without a
per-industry table or a hard-coded column per attribute.

Purely additive: no existing column, index, or constraint is touched, and
no row's existing data changes. Every pre-Phase-24 product gets
`attributes = NULL` (not `{}`) — NULL correctly means "no attributes were
ever set," which is the honest state for old rows; the application layer
treats NULL and `{}` the same way (nothing to display), so there's no
reason to fabricate an empty-object value for millions of potential rows
just to avoid NULL.

Revision ID: a2c4e6b8d0f2
Revises: f0b2d4a6c8e0
Create Date: 2026-09-02 00:00:04

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a2c4e6b8d0f2"
down_revision: str | None = "f0b2d4a6c8e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("products", sa.Column("attributes", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "attributes")

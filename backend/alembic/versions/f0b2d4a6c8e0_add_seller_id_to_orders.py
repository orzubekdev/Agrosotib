"""add_seller_id_to_orders

Phase 23 (farmer -> seller domain migration), step 4 of 4. Same treatment as
e9a1c3e5b7f9 (products), applied to `orders`: adds `seller_id` alongside the
existing, still-live `farmer_id`, backfills it, constrains and indexes it,
and leaves `farmer_id` untouched. See that migration's docstring and
docs/PHASE_23_FARMER_TO_SELLER.md for the full rationale.

`checkout_service.py` and `rfq_service.py` — the only two places that
construct an `Order` row — now write both `farmer_id` and `seller_id` for
every new order, so the columns never drift apart going forward.

Revision ID: f0b2d4a6c8e0
Revises: e9a1c3e5b7f9
Create Date: 2026-09-02 00:00:03

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f0b2d4a6c8e0"
down_revision: str | None = "e9a1c3e5b7f9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("seller_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.execute("UPDATE orders SET seller_id = farmer_id")
    op.create_foreign_key(
        "fk_orders_seller_id_seller_profiles",
        "orders",
        "seller_profiles",
        ["seller_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_orders_seller_id", "orders", ["seller_id"])
    op.alter_column("orders", "seller_id", nullable=False)


def downgrade() -> None:
    op.drop_index("ix_orders_seller_id", table_name="orders")
    op.drop_constraint("fk_orders_seller_id_seller_profiles", "orders", type_="foreignkey")
    op.drop_column("orders", "seller_id")

"""delivery proof-of-delivery (spec §75)

Revision ID: ef26b4d92d00
Revises: c1e3f5a7b9d2
Create Date: 2026-08-30 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ef26b4d92d00"
down_revision: str | Sequence[str] | None = "c1e3f5a7b9d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("driver_assignments", sa.Column("proof_photo_url", sa.Text(), nullable=True))
    op.add_column(
        "driver_assignments", sa.Column("proof_signature_url", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("driver_assignments", "proof_signature_url")
    op.drop_column("driver_assignments", "proof_photo_url")

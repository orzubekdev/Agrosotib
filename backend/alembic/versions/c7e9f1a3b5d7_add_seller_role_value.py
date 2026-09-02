"""add_seller_role_value

Phase 23 (farmer -> seller domain migration), step 1 of 4. Widens the
`user_role` Postgres enum with a new SELLER value.

IMPORTANT, found by actually running this chain against a live database
rather than assuming: this project's alembic/env.py wraps an entire
`alembic upgrade` invocation in ONE transaction (`transaction_per_migration`
is not set), not one transaction per migration file. That means splitting
"add the value" and "use the value" across two migration *files* does NOT,
by itself, give them separate transactions when both run in the same
`alembic upgrade head` command — Postgres would still reject the later UPDATE
with "unsafe use of new value of enum type" because the ADD VALUE from
earlier in the same run hasn't actually committed yet.

The fix is the explicit `op.execute("COMMIT")` below: it forces a real
transaction boundary right after the ADD VALUE, so SELLER is durably
committed before ANY later migration in the same run (including
d8f0a2c4b6e8, next in this chain) tries to read/write it — regardless of
whether the operator runs migrations one at a time or all at once. The only
downside is this migration is no longer atomic with whatever ran before it
in the same invocation, which is fine here: ADD VALUE is a pure, harmless
widening with nothing to roll back if something later in the chain fails.

FARMER is NOT removed from the enum here or anywhere in this chain — Postgres
has no `ALTER TYPE ... DROP VALUE`, and there's no need to pay for the
full type-rebuild dance (see other migrations' downgrade() for that pattern)
just to retire a value. FARMER stays defined, unused going forward.

Revision ID: c7e9f1a3b5d7
Revises: b3c5e7f9a1d4
Create Date: 2026-09-02 00:00:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c7e9f1a3b5d7"
down_revision: str | None = "b3c5e7f9a1d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'SELLER'")
    # Force a real commit here — see the module docstring for why this is
    # required (not just belt-and-suspenders) in this project's alembic setup.
    op.execute("COMMIT")


def downgrade() -> None:
    # Postgres has no ALTER TYPE ... DROP VALUE. Shrinking the enum back to
    # its pre-Phase-23 4 values would require the full type-swap dance (see
    # e.g. d4f6a8c0e2b4's downgrade for the pattern) — deliberately not done
    # here: the migration before this one in the downgrade path (d8f0a2c4b6e8)
    # already moves every SELLER row back to FARMER, so by the time this
    # downgrade runs no row references SELLER. Leaving the now-unused value
    # defined in the type is harmless and avoids an unnecessary destructive
    # rebuild on the way down.
    pass

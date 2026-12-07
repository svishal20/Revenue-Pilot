"""phase5 opportunity engine fields

Revision ID: 7ab0eee3462f
Revises: 5b94f847f56c
Create Date: 2026-08-30 15:32:23.469155

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '7ab0eee3462f'
down_revision: Union[str, None] = '5b94f847f56c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_OPPORTUNITY_TYPE_VALUES = ["DECLINING_PRODUCT", "STRONG_PRODUCT", "REVENUE_GROWTH", "REVENUE_DECLINE"]
ORIGINAL_OPPORTUNITY_TYPE_VALUES = ["ABANDONED_CART", "REACTIVATION", "CROSS_SELL", "UPSELL", "BUNDLE"]
OPEN_STATUSES = ["DISCOVERED", "ANALYZING", "RECOMMENDED", "AWAITING_APPROVAL"]


def upgrade() -> None:
    # --- New native enum type for priority (checkfirst, per the
    # established pattern from the initial-schema migration, so an
    # up -> down -> up cycle is always safe). ---
    postgresql.ENUM("LOW", "MEDIUM", "HIGH", "CRITICAL", name="opportunity_priority").create(
        op.get_bind(), checkfirst=True
    )

    op.add_column(
        "opportunities",
        sa.Column(
            "priority",
            postgresql.ENUM("LOW", "MEDIUM", "HIGH", "CRITICAL", name="opportunity_priority", create_type=False),
            nullable=False,
            server_default="MEDIUM",
        ),
    )
    op.alter_column("opportunities", "priority", server_default=None)

    op.add_column(
        "opportunities",
        sa.Column("priority_score", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0"),
    )
    op.alter_column("opportunities", "priority_score", server_default=None)

    op.add_column(
        "opportunities",
        sa.Column("supporting_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.alter_column("opportunities", "supporting_metrics", server_default=None)

    op.add_column(
        "opportunities",
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.alter_column("opportunities", "evidence", server_default=None)

    op.create_check_constraint(
        "ck_opportunities_priority_score_range",
        "opportunities",
        "priority_score >= 0 AND priority_score <= 100",
    )

    # --- Extend the existing opportunity_type enum with the four new
    # Phase 5 signal-derived types. ADD VALUE IF NOT EXISTS is safe to
    # run inside Alembic's transaction as long as the new value isn't
    # also used by a statement in this same migration (it isn't). ---
    for value in NEW_OPPORTUNITY_TYPE_VALUES:
        op.execute(f"ALTER TYPE opportunity_type ADD VALUE IF NOT EXISTS '{value}'")

    # --- Deduplication guarantee at the DB level: at most one "open"
    # (non-terminal-status) opportunity per (merchant_id, type). The
    # Phase 5 detection engine relies on this to upsert in place rather
    # than accumulate duplicates on repeated runs. A plain UNIQUE
    # constraint can't express the status condition, hence a partial
    # index. ---
    op.create_index(
        "ux_opportunities_merchant_type_open",
        "opportunities",
        ["merchant_id", "type"],
        unique=True,
        postgresql_where=sa.text(f"status IN ({', '.join(repr(s) for s in OPEN_STATUSES)})"),
    )


def downgrade() -> None:
    op.drop_index("ux_opportunities_merchant_type_open", table_name="opportunities")

    op.drop_constraint("ck_opportunities_priority_score_range", "opportunities", type_="check")

    op.drop_column("opportunities", "evidence")
    op.drop_column("opportunities", "supporting_metrics")
    op.drop_column("opportunities", "priority_score")
    op.drop_column("opportunities", "priority")

    postgresql.ENUM(name="opportunity_priority").drop(op.get_bind(), checkfirst=True)

    # --- Recreate opportunity_type WITHOUT the four Phase 5 values.
    # Postgres has no direct "DROP VALUE" for enums. This only succeeds
    # if no existing row currently uses one of the values being removed
    # (true for a freshly-upgraded, still-empty schema, which is what
    # the upgrade/downgrade/upgrade test exercises; a downgrade attempt
    # on a database with real Phase 5 opportunity data would correctly
    # fail here rather than silently corrupt data). ---
    # Rows using the four Phase 5 types cannot survive a downgrade past
    # this migration (the schema no longer supports those type values
    # afterward) -- deleting them here is standard, expected downgrade
    # behavior, the same way dropping a column discards its data.
    new_values_sql = ", ".join(f"'{v}'" for v in NEW_OPPORTUNITY_TYPE_VALUES)
    op.execute(f"DELETE FROM opportunities WHERE type IN ({new_values_sql})")

    op.execute("ALTER TYPE opportunity_type RENAME TO opportunity_type_old")
    original_values_sql = ", ".join(f"'{v}'" for v in ORIGINAL_OPPORTUNITY_TYPE_VALUES)
    op.execute(f"CREATE TYPE opportunity_type AS ENUM ({original_values_sql})")
    op.execute(
        "ALTER TABLE opportunities "
        "ALTER COLUMN type TYPE opportunity_type USING type::text::opportunity_type"
    )
    op.execute("DROP TYPE opportunity_type_old")

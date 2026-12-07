"""phase8 actions margin percent

Adds `margin_percent` (nullable -- the `actions` table is brand new as
of the previous migration and has no populated rows yet, so no
server_default backfill dance is needed here) to `actions`: the
projected post-discount gross margin % supplied at preview time,
persisted so the Phase 8 execution engine's mandatory pre-execution
policy recheck evaluates the exact same margin figure the merchant/
agent saw at preview time rather than one that could silently drift.

Revision ID: 54d401a5edcb
Revises: 0f4dbd8a00a9
Create Date: 2026-09-04 18:02:35.885789

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '54d401a5edcb'
down_revision: Union[str, None] = '0f4dbd8a00a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("actions", sa.Column("margin_percent", sa.Numeric(precision=5, scale=2), nullable=True))
    op.create_check_constraint(
        "ck_actions_margin_percent_range",
        "actions",
        "margin_percent IS NULL OR (margin_percent >= 0 AND margin_percent <= 100)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_actions_margin_percent_range", "actions", type_="check")
    op.drop_column("actions", "margin_percent")

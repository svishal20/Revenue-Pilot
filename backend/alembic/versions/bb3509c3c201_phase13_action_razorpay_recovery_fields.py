"""phase13_action_razorpay_recovery_fields

Adds the columns app/models/action.py::Action needs to execute a REAL
Razorpay Test Mode recovery (Phase 13):

  - payment_id: which specific FAILED Payment this action targets
    (required for PAYMENT_RECOVERY, validated in
    app/modules/execution/service.py).
  - provider_reference_id / provider_payment_link_url / provider_status:
    populated only after a successful LIVE-mode Razorpay Payment Link
    creation -- never for SIMULATE mode, never a secret.

Revision ID: bb3509c3c201
Revises: 3081d8231245
Create Date: 2026-09-05 13:45:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'bb3509c3c201'
down_revision: Union[str, None] = '3081d8231245'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("actions", sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("actions", sa.Column("provider_reference_id", sa.String(length=64), nullable=True))
    op.add_column("actions", sa.Column("provider_payment_link_url", sa.String(length=512), nullable=True))
    op.add_column("actions", sa.Column("provider_status", sa.String(length=32), nullable=True))
    op.create_index("ix_actions_payment_id", "actions", ["payment_id"])
    op.create_foreign_key(
        "fk_actions_payment_id_payments",
        "actions",
        "payments",
        ["payment_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_actions_payment_id_payments", "actions", type_="foreignkey")
    op.drop_index("ix_actions_payment_id", table_name="actions")
    op.drop_column("actions", "provider_status")
    op.drop_column("actions", "provider_payment_link_url")
    op.drop_column("actions", "provider_reference_id")
    op.drop_column("actions", "payment_id")

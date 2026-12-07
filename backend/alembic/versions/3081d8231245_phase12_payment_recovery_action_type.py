"""phase12_payment_recovery_action_type

Extends the existing `policy_action_type` enum with PAYMENT_RECOVERY
(app/models/enums.py::PolicyActionType.PAYMENT_RECOVERY) -- the AI
Revenue Recovery Agent's structured recovery proposal tool
(app/modules/agent/tools.py::propose_recovery_action) evaluates this
action type against the real Policy Engine, and Phase 13 wires it to
real Razorpay Test Mode execution. Follows the exact same
ADD-VALUE-then-rebuild-on-downgrade pattern already used by
7ab0eee3462f (Phase 5's opportunity_type extension).

Revision ID: 3081d8231245
Revises: 070d049a900b
Create Date: 2026-09-05 13:38:58.785040

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '3081d8231245'
down_revision: Union[str, None] = '070d049a900b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_POLICY_ACTION_TYPE_VALUES = ["PAYMENT_RECOVERY"]
ORIGINAL_POLICY_ACTION_TYPE_VALUES = [
    "DISCOUNT_OFFER", "WIN_BACK_OUTREACH", "LOYALTY_REWARD",
    "UPSELL_OFFER", "CROSS_SELL_OFFER", "REACTIVATION_OFFER",
]


def upgrade() -> None:
    for value in NEW_POLICY_ACTION_TYPE_VALUES:
        op.execute(f"ALTER TYPE policy_action_type ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    # Rows using PAYMENT_RECOVERY cannot survive a downgrade past this
    # migration (the schema no longer supports that value afterward) --
    # deleting them here is standard, expected downgrade behavior, the
    # same way dropping a column discards its data. Correctly fails
    # loudly (via the FK/data still referencing them elsewhere) rather
    # than silently corrupting data if that's ever untrue in practice.
    op.execute("DELETE FROM actions WHERE action_type IN ('PAYMENT_RECOVERY')")

    op.execute("ALTER TYPE policy_action_type RENAME TO policy_action_type_old")
    original_values_sql = ", ".join(f"'{v}'" for v in ORIGINAL_POLICY_ACTION_TYPE_VALUES)
    op.execute(f"CREATE TYPE policy_action_type AS ENUM ({original_values_sql})")
    op.execute(
        "ALTER TABLE actions "
        "ALTER COLUMN action_type TYPE policy_action_type USING action_type::text::policy_action_type"
    )
    op.execute("DROP TYPE policy_action_type_old")

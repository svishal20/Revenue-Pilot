"""phase7 policy guardrails and actions

Adds the Phase 7 guardrail fields to the existing (already-populated)
`policies` table and creates the `actions` table — the ledger the
deterministic Policy Engine's batched context loader reads (cooldown /
outreach-attempt / spend aggregates) and the Phase 8 execution engine
writes to (preview -> execute -> audit).

Every new NOT NULL column on `policies` is added with an explicit
`server_default` so the migration succeeds against the seeded demo
merchant's existing row (and any other populated data) without a null
constraint violation, then the server default is dropped so future
inserts must supply a value at the application layer (matching the
pattern established in the Phase 5 migration).

Revision ID: 0f4dbd8a00a9
Revises: 8b976ad07b59
Create Date: 2026-09-04 17:49:48.953541

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0f4dbd8a00a9'
down_revision: Union[str, None] = '8b976ad07b59'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Phase 7 guardrail columns on the existing, populated `policies` table ---
    op.add_column(
        "policies",
        sa.Column("max_discount_amount", sa.Numeric(precision=10, scale=2), nullable=False, server_default="2000"),
    )
    op.alter_column("policies", "max_discount_amount", server_default=None)

    op.add_column(
        "policies",
        sa.Column("min_margin_percent", sa.Numeric(precision=5, scale=2), nullable=False, server_default="15"),
    )
    op.alter_column("policies", "min_margin_percent", server_default=None)

    op.add_column(
        "policies",
        sa.Column("daily_budget", sa.Numeric(precision=12, scale=2), nullable=False, server_default="5000"),
    )
    op.alter_column("policies", "daily_budget", server_default=None)

    op.add_column(
        "policies",
        sa.Column("monthly_budget", sa.Numeric(precision=12, scale=2), nullable=False, server_default="50000"),
    )
    op.alter_column("policies", "monthly_budget", server_default=None)

    op.add_column(
        "policies",
        sa.Column(
            "allowed_segments", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"
        ),
    )
    op.alter_column("policies", "allowed_segments", server_default=None)

    op.add_column(
        "policies",
        sa.Column("cooldown_hours", sa.Integer(), nullable=False, server_default="48"),
    )
    op.alter_column("policies", "cooldown_hours", server_default=None)

    op.add_column(
        "policies",
        sa.Column("max_outreach_attempts", sa.Integer(), nullable=False, server_default="3"),
    )
    op.alter_column("policies", "max_outreach_attempts", server_default=None)

    op.create_check_constraint(
        "ck_policies_max_discount_amount_nonneg", "policies", "max_discount_amount >= 0"
    )
    op.create_check_constraint(
        "ck_policies_min_margin_percent_range",
        "policies",
        "min_margin_percent >= 0 AND min_margin_percent <= 100",
    )
    op.create_check_constraint("ck_policies_daily_budget_nonneg", "policies", "daily_budget >= 0")
    op.create_check_constraint("ck_policies_monthly_budget_nonneg", "policies", "monthly_budget >= 0")
    op.create_check_constraint("ck_policies_cooldown_hours_nonneg", "policies", "cooldown_hours >= 0")
    op.create_check_constraint(
        "ck_policies_max_outreach_attempts_nonneg", "policies", "max_outreach_attempts >= 0"
    )

    # --- New `actions` table: the policy decision / execution ledger ---
    op.create_table(
        "actions",
        sa.Column("merchant_id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=True),
        sa.Column("product_id", sa.UUID(), nullable=True),
        sa.Column("opportunity_id", sa.UUID(), nullable=True),
        sa.Column("policy_id", sa.UUID(), nullable=True),
        sa.Column(
            "action_type",
            sa.Enum(
                "DISCOUNT_OFFER", "WIN_BACK_OUTREACH", "LOYALTY_REWARD", "UPSELL_OFFER",
                "CROSS_SELL_OFFER", "REACTIVATION_OFFER", name="policy_action_type",
            ),
            nullable=False,
        ),
        sa.Column("mode", sa.Enum("SIMULATE", "LIVE", name="execution_mode"), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PREVIEWED", "DENIED", "REQUIRES_REVIEW", "APPROVED", "EXECUTED", "FAILED", "CANCELLED",
                name="action_execution_status",
            ),
            nullable=False,
        ),
        sa.Column("discount_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("estimated_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("decision", sa.Enum("ALLOW", "DENY", "REQUIRES_REVIEW", name="policy_decision"), nullable=False),
        sa.Column("decision_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("policy_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("approved_by", sa.String(length=255), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_reason", sa.String(length=500), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("discount_amount >= 0", name="ck_actions_discount_amount_nonneg"),
        sa.CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100", name="ck_actions_discount_percent_range"
        ),
        sa.CheckConstraint("estimated_cost >= 0", name="ck_actions_estimated_cost_nonneg"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("merchant_id", "idempotency_key", name="uq_actions_merchant_idempotency_key"),
    )
    op.create_index(op.f("ix_actions_customer_id"), "actions", ["customer_id"], unique=False)
    op.create_index(op.f("ix_actions_idempotency_key"), "actions", ["idempotency_key"], unique=False)
    op.create_index(
        "ix_actions_merchant_customer_created", "actions", ["merchant_id", "customer_id", "created_at"],
        unique=False,
    )
    op.create_index(op.f("ix_actions_merchant_id"), "actions", ["merchant_id"], unique=False)
    op.create_index("ix_actions_merchant_status", "actions", ["merchant_id", "status"], unique=False)
    op.create_index(op.f("ix_actions_opportunity_id"), "actions", ["opportunity_id"], unique=False)
    op.create_index(op.f("ix_actions_policy_id"), "actions", ["policy_id"], unique=False)
    op.create_index(op.f("ix_actions_product_id"), "actions", ["product_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_actions_product_id"), table_name="actions")
    op.drop_index(op.f("ix_actions_policy_id"), table_name="actions")
    op.drop_index(op.f("ix_actions_opportunity_id"), table_name="actions")
    op.drop_index("ix_actions_merchant_status", table_name="actions")
    op.drop_index(op.f("ix_actions_merchant_id"), table_name="actions")
    op.drop_index("ix_actions_merchant_customer_created", table_name="actions")
    op.drop_index(op.f("ix_actions_idempotency_key"), table_name="actions")
    op.drop_index(op.f("ix_actions_customer_id"), table_name="actions")
    op.drop_table("actions")
    postgresql.ENUM(name="policy_decision").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="action_execution_status").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="execution_mode").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="policy_action_type").drop(op.get_bind(), checkfirst=True)

    op.drop_constraint("ck_policies_max_outreach_attempts_nonneg", "policies", type_="check")
    op.drop_constraint("ck_policies_cooldown_hours_nonneg", "policies", type_="check")
    op.drop_constraint("ck_policies_monthly_budget_nonneg", "policies", type_="check")
    op.drop_constraint("ck_policies_daily_budget_nonneg", "policies", type_="check")
    op.drop_constraint("ck_policies_min_margin_percent_range", "policies", type_="check")
    op.drop_constraint("ck_policies_max_discount_amount_nonneg", "policies", type_="check")

    op.drop_column("policies", "max_outreach_attempts")
    op.drop_column("policies", "cooldown_hours")
    op.drop_column("policies", "allowed_segments")
    op.drop_column("policies", "monthly_budget")
    op.drop_column("policies", "daily_budget")
    op.drop_column("policies", "min_margin_percent")
    op.drop_column("policies", "max_discount_amount")

import uuid
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Numeric
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPKMixin


class Policy(Base, UUIDPKMixin, TimestampMixin):
    """
    One policy row per merchant. Read and enforced by the deterministic
    Policy Engine (Phase 7 — app/modules/policies/engine.py) — the LLM
    agent (Phase 6) and the execution engine (Phase 8) have no path
    that bypasses this table, regardless of what a user's prompt asks
    for or what an opportunity recommends.

    Field groups (each maps to one or more deterministic rules in the
    engine — see engine.py for the exact evaluation logic and reason
    codes):
      - Discount guardrails: max_discount_percent, max_discount_amount,
        min_margin_percent.
      - Spend guardrails: max_transaction_amount (per-action cap),
        daily_budget / monthly_budget (rolling aggregate caps).
      - Targeting guardrails: allowed_segments (empty = all allowed).
      - Frequency guardrails: cooldown_hours, max_outreach_attempts.
      - Action-type exceptions: allowed_actions / blocked_actions act as
        an allowlist/blocklist "exception list" layered on top of the
        numeric rules above — e.g. a merchant can blanket-block
        `win_back_outreach` regardless of how conservative its numbers
        are.
      - approval_required: when true, any action that would otherwise
        be ALLOWed is instead downgraded to REQUIRES_REVIEW — a global
        human-in-the-loop switch independent of the specific numeric
        guardrails.
    """
    __tablename__ = "policies"
    __table_args__ = (
        CheckConstraint(
            "max_discount_percent >= 0 AND max_discount_percent <= 100",
            name="ck_policies_max_discount_percent_range",
        ),
        CheckConstraint("max_campaign_budget >= 0", name="ck_policies_max_campaign_budget_nonneg"),
        CheckConstraint("max_transaction_amount >= 0", name="ck_policies_max_transaction_amount_nonneg"),
        CheckConstraint("max_discount_amount >= 0", name="ck_policies_max_discount_amount_nonneg"),
        CheckConstraint(
            "min_margin_percent >= 0 AND min_margin_percent <= 100",
            name="ck_policies_min_margin_percent_range",
        ),
        CheckConstraint("daily_budget >= 0", name="ck_policies_daily_budget_nonneg"),
        CheckConstraint("monthly_budget >= 0", name="ck_policies_monthly_budget_nonneg"),
        CheckConstraint("cooldown_hours >= 0", name="ck_policies_cooldown_hours_nonneg"),
        CheckConstraint("max_outreach_attempts >= 0", name="ck_policies_max_outreach_attempts_nonneg"),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    max_discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("10"))
    max_campaign_budget: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("20000")
    )
    max_transaction_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("50000")
    )
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allowed_actions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    blocked_actions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    # --- Phase 7 guardrail additions ---
    max_discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("2000"))
    min_margin_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("15"))
    daily_budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("5000"))
    monthly_budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("50000"))
    # List of CustomerSegment .value strings this policy permits targeting.
    # An empty list means "no segment restriction" (all segments allowed).
    allowed_segments: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    cooldown_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=48)
    max_outreach_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    merchant = relationship("Merchant")

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ActionExecutionStatus, ExecutionMode, PolicyActionType, PolicyDecision
from app.models.mixins import TimestampMixin, UUIDPKMixin


class Action(Base, UUIDPKMixin, TimestampMixin):
    """
    A single, concrete growth action: evaluated against the merchant's
    Policy (Phase 7), then — if allowed/approved — executed (Phase 8).

    This is the persistent record the policy engine's batched context
    loader (app/modules/policies/context.py) reads to enforce cooldown
    and outreach-attempt-count guardrails (via `created_at` per
    customer) and daily/monthly spend guardrails (via `estimated_cost`
    on rows with status=EXECUTED). It is also the execution ledger the
    Phase 8 execution router creates and updates.

    `idempotency_key` is unique per merchant when present, so retrying
    a request with the same key is provably safe — see
    app/modules/execution/service.py.
    """
    __tablename__ = "actions"
    __table_args__ = (
        Index("ix_actions_merchant_customer_created", "merchant_id", "customer_id", "created_at"),
        Index("ix_actions_merchant_status", "merchant_id", "status"),
        UniqueConstraint("merchant_id", "idempotency_key", name="uq_actions_merchant_idempotency_key"),
        CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100", name="ck_actions_discount_percent_range"
        ),
        CheckConstraint("discount_amount >= 0", name="ck_actions_discount_amount_nonneg"),
        CheckConstraint("estimated_cost >= 0", name="ck_actions_estimated_cost_nonneg"),
        CheckConstraint(
            "margin_percent IS NULL OR (margin_percent >= 0 AND margin_percent <= 100)",
            name="ck_actions_margin_percent_range",
        ),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    policy_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("policies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Phase 13: the specific FAILED Payment a PAYMENT_RECOVERY action
    # targets. Required (validated in app/modules/execution/service.py)
    # for that action type, unused by every other action type.
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("payments.id", ondelete="SET NULL"), nullable=True, index=True
    )

    action_type: Mapped[PolicyActionType] = mapped_column(
        Enum(PolicyActionType, name="policy_action_type"), nullable=False
    )
    mode: Mapped[ExecutionMode] = mapped_column(
        Enum(ExecutionMode, name="execution_mode"), nullable=False, default=ExecutionMode.SIMULATE
    )
    status: Mapped[ActionExecutionStatus] = mapped_column(
        Enum(ActionExecutionStatus, name="action_execution_status"),
        nullable=False,
        default=ActionExecutionStatus.PREVIEWED,
    )

    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    # Projected post-discount gross margin % for this action, as supplied by the caller at preview
    # time -- there is no real per-unit cost ledger to derive this from automatically (see
    # Product.margin_band, which is only a qualitative band). Persisted (rather than recomputed) so
    # the Phase 8 execution engine's mandatory pre-execution policy recheck evaluates the exact same
    # margin figure the merchant/agent saw at preview time, not a value that could silently drift.
    margin_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    decision: Mapped[PolicyDecision] = mapped_column(Enum(PolicyDecision, name="policy_decision"), nullable=False)
    decision_reasons: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    policy_snapshot: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )  # the exact guardrail values evaluated against, frozen at decision time

    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Phase 13: populated only for a LIVE PAYMENT_RECOVERY action that
    # successfully created a real Razorpay Test Mode Payment Link (see
    # app/modules/execution/service.py::_attempt_execution). Never
    # populated for SIMULATE mode -- there is no real provider call to
    # reference. `provider_reference_id` is Razorpay's own Payment Link
    # id (e.g. "plink_..."), safe to display; no secret is ever stored
    # here.
    provider_reference_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider_payment_link_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    provider_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    merchant = relationship("Merchant")
    customer = relationship("Customer")
    product = relationship("Product")
    opportunity = relationship("Opportunity")
    policy = relationship("Policy")
    payment = relationship("Payment")

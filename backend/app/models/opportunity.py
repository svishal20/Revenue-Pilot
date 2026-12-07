import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ActionStatus, OpportunityPriority, OpportunityType, RiskLevel
from app.models.mixins import TimestampMixin, UUIDPKMixin

# Non-terminal statuses -- an opportunity in one of these is still
# "open" for the Phase 5 detection engine to refresh in place on
# re-run. See app/modules/opportunities/detection.py. Enforced at the
# DB level by a partial unique index (below).
OPEN_STATUSES = (
    ActionStatus.DISCOVERED,
    ActionStatus.ANALYZING,
    ActionStatus.RECOMMENDED,
    ActionStatus.AWAITING_APPROVAL,
)
_OPEN_STATUS_NAMES = tuple(s.name for s in OPEN_STATUSES)


class Opportunity(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "opportunities"
    __table_args__ = (
        Index("ix_opportunities_merchant_status", "merchant_id", "status"),
        Index("ix_opportunities_merchant_type", "merchant_id", "type"),
        CheckConstraint("estimated_revenue >= 0", name="ck_opportunities_estimated_revenue_nonneg"),
        CheckConstraint("estimated_cost >= 0", name="ck_opportunities_estimated_cost_nonneg"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name="ck_opportunities_confidence_range"
        ),
        CheckConstraint(
            "priority_score >= 0 AND priority_score <= 100", name="ck_opportunities_priority_score_range"
        ),
        # Deduplication guarantee: at most one "open" (non-terminal)
        # opportunity per (merchant_id, type). The Phase 5 detection
        # engine relies on this to upsert in place on repeated runs
        # rather than accumulate duplicates.
        Index(
            "ux_opportunities_merchant_type_open", "merchant_id", "type",
            unique=True,
            postgresql_where=f"status IN ({', '.join(repr(n) for n in _OPEN_STATUS_NAMES)})",
        ),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[OpportunityType] = mapped_column(Enum(OpportunityType, name="opportunity_type"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    # Stored as JSONB arrays of UUID strings rather than a join table —
    # an opportunity's affected set is a point-in-time analytical
    # snapshot, not a relationship that needs independent querying.
    affected_customer_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    affected_product_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    estimated_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    estimated_roi: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel, name="risk_level"), nullable=False)
    status: Mapped[ActionStatus] = mapped_column(
        Enum(ActionStatus, name="action_status"), nullable=False, default=ActionStatus.DISCOVERED
    )

    # --- Phase 5 additions ---
    priority: Mapped[OpportunityPriority] = mapped_column(
        Enum(OpportunityPriority, name="opportunity_priority"), nullable=False, default=OpportunityPriority.MEDIUM
    )
    priority_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    # Observed metrics backing the opportunity (e.g. counts, thresholds
    # used) -- distinct from `evidence`, which holds the more detailed
    # supporting data (e.g. per-product before/after figures).
    supporting_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    merchant = relationship("Merchant")

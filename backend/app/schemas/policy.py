from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CustomerSegment, PolicyActionType, PolicyDecision


class PolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    max_discount_percent: Decimal
    max_campaign_budget: Decimal
    max_transaction_amount: Decimal
    approval_required: bool
    allowed_actions: list[str]
    blocked_actions: list[str]
    # --- Phase 7 guardrail additions ---
    max_discount_amount: Decimal
    min_margin_percent: Decimal
    daily_budget: Decimal
    monthly_budget: Decimal
    allowed_segments: list[str]
    cooldown_hours: int
    max_outreach_attempts: int
    updated_at: datetime


class PolicySimulateRequest(BaseModel):
    """
    A hypothetical action to run through the deterministic policy
    engine (app/modules/policies/engine.py) WITHOUT creating an Action
    row or executing anything -- purely a what-if evaluation against
    this merchant's real, current policy and real action history.
    """

    action_type: PolicyActionType
    customer_id: UUID | None = Field(
        default=None,
        description=(
            "If provided, must be a real customer of the current merchant. Its segment is looked "
            "up from real data (overriding customer_segment) and its history feeds the cooldown / "
            "outreach-attempt checks."
        ),
    )
    product_id: UUID | None = Field(
        default=None, description="If provided, must be a real product of the current merchant."
    )
    customer_segment: CustomerSegment | None = Field(
        default=None,
        description="Used only when customer_id is omitted, for an abstract 'what if this segment' check.",
    )
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0)
    estimated_cost: Decimal = Field(default=Decimal("0"), ge=0)
    margin_percent: Decimal | None = Field(default=None, ge=0, le=100)

    @field_validator("discount_percent", "discount_amount", "estimated_cost", "margin_percent")
    @classmethod
    def _reject_nan_inf(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and not v.is_finite():
            raise ValueError("must be a finite number")
        return v


class PolicySimulateResponse(BaseModel):
    decision: PolicyDecision
    reasons: list[str]
    policy_snapshot: dict
    evaluated_at: datetime

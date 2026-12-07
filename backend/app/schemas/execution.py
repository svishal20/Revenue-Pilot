from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    ActionExecutionStatus,
    CustomerSegment,
    ExecutionMode,
    PolicyActionType,
    PolicyDecision,
)


class ExecutionPreviewRequest(BaseModel):
    """
    Describes a hypothetical growth action to evaluate against this
    merchant's REAL, current policy and REAL action history, and (unlike
    POST /api/policies/simulate) persists the result as an Action row --
    this IS the "action preview" step the eventual POST /api/execution/execute
    call references by id. Never executes anything by itself.
    """

    action_type: PolicyActionType
    customer_id: UUID | None = None
    product_id: UUID | None = None
    opportunity_id: UUID | None = None
    payment_id: UUID | None = Field(
        default=None,
        description=(
            "Required for action_type=payment_recovery: the specific FAILED Payment this action "
            "targets. Ignored (must be omitted) for every other action_type. LIVE-mode execution "
            "creates a real Razorpay Test Mode Payment Link for this exact payment -- see "
            "app/modules/execution/service.py."
        ),
    )
    customer_segment: CustomerSegment | None = Field(
        default=None, description="Used only when customer_id is omitted."
    )
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0)
    estimated_cost: Decimal = Field(default=Decimal("0"), ge=0)
    margin_percent: Decimal | None = Field(default=None, ge=0, le=100)
    mode: ExecutionMode = ExecutionMode.SIMULATE
    idempotency_key: str | None = Field(
        default=None,
        max_length=128,
        description=(
            "If a previous preview with this exact key exists for this merchant, that SAME Action "
            "row is returned instead of creating a new one -- retrying a preview request is safe."
        ),
    )

    @field_validator("discount_percent", "discount_amount", "estimated_cost", "margin_percent")
    @classmethod
    def _reject_nan_inf(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and not v.is_finite():
            raise ValueError("must be a finite number")
        return v

    @field_validator("idempotency_key")
    @classmethod
    def _reject_blank_key(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("idempotency_key must not be blank")
        return v

    @model_validator(mode="after")
    def _payment_id_matches_action_type(self) -> "ExecutionPreviewRequest":
        if self.action_type == PolicyActionType.PAYMENT_RECOVERY:
            if self.payment_id is None:
                raise ValueError("payment_id is required for action_type=payment_recovery")
        elif self.payment_id is not None:
            raise ValueError("payment_id is only valid for action_type=payment_recovery")
        return self


class ExecutionExecuteRequest(BaseModel):
    """
    Executes a previously-previewed action by id. The policy is always
    re-evaluated against the CURRENT policy and CURRENT action history
    immediately before execution -- a decision made at preview time is
    never trusted blindly, since time has passed and budgets/cooldowns/
    outreach counts may have changed.
    """

    action_id: UUID
    approved_by: str | None = Field(
        default=None,
        max_length=255,
        description="Required to execute an action whose current status is REQUIRES_REVIEW.",
    )

    @field_validator("approved_by")
    @classmethod
    def _reject_blank_approver(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("approved_by must not be blank")
        return v


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    customer_id: UUID | None
    product_id: UUID | None
    opportunity_id: UUID | None
    payment_id: UUID | None
    policy_id: UUID | None
    action_type: PolicyActionType
    mode: ExecutionMode
    status: ActionExecutionStatus
    discount_percent: Decimal
    discount_amount: Decimal
    estimated_cost: Decimal
    margin_percent: Decimal | None
    decision: PolicyDecision
    decision_reasons: list[str]
    policy_snapshot: dict
    idempotency_key: str | None
    approved_by: str | None
    approved_at: datetime | None
    executed_at: datetime | None
    failure_reason: str | None
    provider_reference_id: str | None = Field(
        default=None, description="Razorpay's own Payment Link id (e.g. 'plink_...'), safe to display."
    )
    provider_payment_link_url: str | None = Field(
        default=None, description="The Razorpay Test Mode Payment Link URL to share with the customer."
    )
    provider_status: str | None = Field(
        default=None, description="Razorpay's own Payment Link status (e.g. 'created', 'paid', 'expired')."
    )
    created_at: datetime
    updated_at: datetime

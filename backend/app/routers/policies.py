from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.modules.policies import service
from app.schemas.policy import PolicyOut, PolicySimulateRequest, PolicySimulateResponse

router = APIRouter(prefix="/api/policies", tags=["policies"])


@router.get("", response_model=PolicyOut)
def get_policy(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    """
    Returns the current merchant's policy configuration, including the
    Phase 7 guardrail fields. Read-only -- see POST /api/policies/simulate
    for evaluating a hypothetical action, and the Phase 8 execution
    router for actually enforcing this policy against real actions.
    """
    policy = service.get_policy(db, merchant.id)
    if policy is None:
        raise NotFoundError("No policy configured for this merchant")
    return PolicyOut.model_validate(policy)


@router.post("/simulate", response_model=PolicySimulateResponse)
def simulate_policy(
    payload: PolicySimulateRequest,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    """
    Runs a hypothetical action through the deterministic Phase 7
    Policy Engine (app/modules/policies/engine.py) against this
    merchant's REAL, current policy and REAL action history --
    without creating an Action row or executing anything. Returns
    ALLOW / DENY / REQUIRES_REVIEW plus every guardrail reason that
    applied, and the exact policy values evaluated against.

    404s if this merchant has no policy configured yet (matching
    GET /api/policies), or if a supplied customer_id/product_id does
    not belong to this merchant.
    """
    policy = service.get_policy(db, merchant.id)
    if policy is None:
        raise NotFoundError("No policy configured for this merchant")

    action_input = service.resolve_action_eval_input(
        db,
        merchant.id,
        action_type=payload.action_type,
        customer_id=payload.customer_id,
        product_id=payload.product_id,
        customer_segment=payload.customer_segment,
        discount_percent=payload.discount_percent,
        discount_amount=payload.discount_amount,
        estimated_cost=payload.estimated_cost,
        margin_percent=payload.margin_percent,
    )
    result = service.simulate(db, merchant.id, policy, action_input)

    return PolicySimulateResponse(
        decision=result.decision,
        reasons=result.reasons,
        policy_snapshot=result.policy_snapshot,
        evaluated_at=datetime.now(timezone.utc),
    )


@router.get("/{policy_id}", response_model=PolicyOut)
def get_policy_by_id(
    policy_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    policy = service.get_policy_by_id(db, merchant.id, policy_id)
    if policy is None:
        raise NotFoundError("Policy not found")
    return PolicyOut.model_validate(policy)

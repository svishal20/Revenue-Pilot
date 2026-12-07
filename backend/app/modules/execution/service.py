"""
Phase 8 execution engine, extended in Phase 13 with one real
side-effecting integration.

The pipeline is always:
    opportunity (optional) -> action preview -> policy evaluation
        -> ALLOW / DENY / REQUIRES_REVIEW (persisted as an Action row)
        -> [approval, if REQUIRES_REVIEW] -> policy RE-evaluation
        -> execution attempt -> terminal Action status -> audit log

There is exactly one deterministic rule implementation
(app.modules.policies.engine.evaluate) used at BOTH preview time and
again, mandatorily, immediately before execution -- an action can never
reach a real execution attempt without being checked against the
merchant's CURRENT policy and CURRENT action history, no matter what
decision it received at preview time. Budgets, cooldowns, and outreach
counts are all time-dependent, so the two evaluations can legitimately
disagree.

PHASE 13 -- LIVE execution: for exactly one action_type
(PAYMENT_RECOVERY), ExecutionMode.LIVE is real: it creates an actual
Razorpay Test Mode Payment Link via app.modules.razorpay.adapter,
scoped to a single pre-validated, merchant-owned, still-FAILED Payment
row. Every other action_type still only ever supports SIMULATE -- there
is no real outreach/discount-application provider integrated, and this
project intentionally implements exactly one real recovery action
extremely well rather than many shallow ones.
"""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import (
    InvalidActionStateError,
    NotFoundError,
    PolicyViolationError,
    RequiresApprovalError,
)
from app.models.action import Action
from app.models.enums import ActionExecutionStatus, ActorType, ExecutionMode, PaymentStatus, PolicyActionType, PolicyDecision
from app.models.payment import Payment
from app.models.product import Product
from app.modules.audit.service import record_audit_log
from app.modules.customers.service import get_customer
from app.modules.opportunities.service import get_opportunity
from app.modules.payments.recovery import compute_recovery_charge_amount
from app.modules.payments.service import get_payment
from app.modules.policies.context import load_policy_context
from app.modules.policies.engine import ActionEvalInput, evaluate
from app.modules.policies.service import InvalidPolicyRequestError, get_policy, resolve_action_eval_input
from app.modules.razorpay.adapter import (
    RazorpayAdapter,
    RazorpayAuthenticationError,
    RazorpayError,
    RazorpayInvalidRequestError,
    RazorpayNotConfiguredError,
    RazorpayProviderError,
    RazorpayTimeoutError,
    build_razorpay_adapter,
)
from app.schemas.common import PaginationParams
from app.schemas.execution import ExecutionExecuteRequest, ExecutionPreviewRequest

# The one action_type Phase 13 allows to actually reach LIVE mode.
LIVE_CAPABLE_ACTION_TYPES = (PolicyActionType.PAYMENT_RECOVERY,)

DECISION_TO_STATUS = {
    PolicyDecision.ALLOW: ActionExecutionStatus.PREVIEWED,
    PolicyDecision.DENY: ActionExecutionStatus.DENIED,
    PolicyDecision.REQUIRES_REVIEW: ActionExecutionStatus.REQUIRES_REVIEW,
}

# Statuses from which an execute call may still proceed. EXECUTED is
# handled separately (idempotent no-op return); DENIED/FAILED/CANCELLED
# are permanently terminal and never executable.
EXECUTABLE_STATUSES = (
    ActionExecutionStatus.PREVIEWED,
    ActionExecutionStatus.REQUIRES_REVIEW,
    ActionExecutionStatus.APPROVED,
)


class UnsupportedExecutionModeError(PolicyViolationError):
    pass


def _require_policy(db: Session, merchant_id: UUID):
    policy = get_policy(db, merchant_id)
    if policy is None:
        raise NotFoundError("No policy configured for this merchant")
    return policy


def preview_action(db: Session, merchant_id: UUID, payload: ExecutionPreviewRequest) -> Action:
    if payload.mode == ExecutionMode.LIVE and payload.action_type not in LIVE_CAPABLE_ACTION_TYPES:
        raise UnsupportedExecutionModeError(
            f"LIVE execution mode is not supported for action_type={payload.action_type.value!r} -- no "
            "real provider is integrated for it. Use SIMULATE, or action_type=payment_recovery for a "
            "real Razorpay Test Mode recovery."
        )

    if payload.idempotency_key:
        existing = db.execute(
            select(Action).where(
                Action.merchant_id == merchant_id, Action.idempotency_key == payload.idempotency_key
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    policy = _require_policy(db, merchant_id)

    if payload.opportunity_id is not None:
        if get_opportunity(db, merchant_id, payload.opportunity_id) is None:
            raise InvalidPolicyRequestError(
                f"opportunity_id {payload.opportunity_id} does not belong to this merchant."
            )

    payment = None
    if payload.payment_id is not None:
        payment = get_payment(db, merchant_id, payload.payment_id)
        if payment is None:
            raise InvalidPolicyRequestError(f"payment_id {payload.payment_id} does not belong to this merchant.")
        if payment.status != PaymentStatus.FAILED:
            raise InvalidPolicyRequestError(
                f"Payment is currently in status '{payment.status.value}', not 'failed' -- only a "
                "failed payment can be proposed for recovery."
            )

    action_input = resolve_action_eval_input(
        db,
        merchant_id,
        action_type=payload.action_type,
        customer_id=payload.customer_id,
        product_id=payload.product_id,
        customer_segment=payload.customer_segment,
        discount_percent=payload.discount_percent,
        discount_amount=payload.discount_amount,
        estimated_cost=payload.estimated_cost,
        margin_percent=payload.margin_percent,
    )
    context = load_policy_context(db, merchant_id)
    result = evaluate(policy, context, action_input)

    action = Action(
        merchant_id=merchant_id,
        customer_id=payload.customer_id,
        product_id=payload.product_id,
        opportunity_id=payload.opportunity_id,
        payment_id=payload.payment_id,
        policy_id=policy.id,
        action_type=payload.action_type,
        mode=payload.mode,
        status=DECISION_TO_STATUS[result.decision],
        discount_percent=payload.discount_percent,
        discount_amount=payload.discount_amount,
        estimated_cost=payload.estimated_cost,
        margin_percent=payload.margin_percent,
        decision=result.decision,
        decision_reasons=result.reasons,
        policy_snapshot=result.policy_snapshot,
        idempotency_key=payload.idempotency_key,
    )
    db.add(action)
    db.flush()

    record_audit_log(
        db,
        merchant_id,
        actor_type=ActorType.SYSTEM,
        event_type="action_previewed",
        entity_type="action",
        entity_id=str(action.id),
        metadata={
            "decision": result.decision.value,
            "reasons": result.reasons,
            "action_type": payload.action_type.value,
        },
    )
    db.commit()
    db.refresh(action)
    return action


class ActionExecutionError(Exception):
    """Internal signal: the execution ATTEMPT itself failed (distinct from a policy DENY, which
    means execution was never attempted at all)."""


def _attempt_live_payment_recovery(db: Session, action: Action, razorpay_adapter: RazorpayAdapter) -> None:
    """
    Phase 13's one real integration. Re-validates everything from
    scratch (never trusts what preview saw) before calling out to
    Razorpay -- the backend, not the frontend or the AI, is
    authoritative right up to the moment of the real API call.
    """
    if action.payment_id is None:
        raise ActionExecutionError("This action has no linked payment to recover.")

    payment = db.execute(
        select(Payment).where(Payment.id == action.payment_id, Payment.merchant_id == action.merchant_id)
    ).scalar_one_or_none()
    if payment is None:
        raise ActionExecutionError("The linked payment no longer belongs to this merchant.")

    # Security recheck: the payment may have already been resolved by a
    # real Razorpay webhook (or a different action) since this action
    # was previewed/approved -- never create a second recovery link for
    # a payment that is no longer FAILED.
    if payment.status != PaymentStatus.FAILED:
        raise ActionExecutionError(
            f"Payment is no longer in 'failed' status (now '{payment.status.value}'); a duplicate "
            "recovery link will not be created."
        )

    order = payment.order
    customer = order.customer if order is not None else None
    currency = order.currency if order is not None else "INR"

    charge_amount = compute_recovery_charge_amount(
        payment.amount, action.discount_percent, action.discount_amount
    )

    try:
        result = razorpay_adapter.create_payment_link(
            amount=charge_amount,
            currency=currency,
            description=f"RevenuePilot payment recovery for order {payment.order_id}",
            reference_id=str(payment.id),
            customer_name=customer.name if customer else None,
            customer_email=customer.email if customer else None,
        )
    except RazorpayNotConfiguredError as exc:
        raise ActionExecutionError(
            "Razorpay Test Mode credentials are not configured on this server; a live recovery link "
            "cannot be created right now."
        ) from exc
    except RazorpayAuthenticationError as exc:
        raise ActionExecutionError(
            "Razorpay rejected the configured credentials; a live recovery link could not be created."
        ) from exc
    except RazorpayInvalidRequestError as exc:
        raise ActionExecutionError(f"Razorpay rejected the recovery request: {exc}") from exc
    except RazorpayTimeoutError as exc:
        raise ActionExecutionError("Timed out contacting Razorpay; please retry.") from exc
    except (RazorpayProviderError, RazorpayError) as exc:
        raise ActionExecutionError("Razorpay returned an unexpected error; please retry.") from exc

    action.provider_reference_id = result.provider_reference_id
    action.provider_payment_link_url = result.short_url
    action.provider_status = result.status


def _attempt_execution(db: Session, action: Action, razorpay_adapter: RazorpayAdapter | None = None) -> None:
    """
    SIMULATE mode never calls a real payment/outreach provider, but it
    DOES perform the real, deterministic checks a live integration would
    have to pass -- so a preview that looked fine can still legitimately
    fail at execution time if the underlying data changed since (exactly
    like a real integration would refuse to act on stale inventory).

    LIVE mode is only reachable for action_type=PAYMENT_RECOVERY (see
    execute_action's guard below) and delegates to
    _attempt_live_payment_recovery for the real Razorpay call.
    """
    if action.product_id is not None:
        product = db.get(Product, action.product_id)
        if product is not None and product.inventory <= 0:
            raise ActionExecutionError(
                f"Product '{product.name}' has zero inventory; cannot fulfill this action."
            )

    if action.mode == ExecutionMode.LIVE:
        _attempt_live_payment_recovery(db, action, razorpay_adapter or build_razorpay_adapter())


def execute_action(
    db: Session,
    merchant_id: UUID,
    payload: ExecutionExecuteRequest,
    razorpay_adapter: RazorpayAdapter | None = None,
) -> Action:
    action = db.execute(
        select(Action)
        .where(Action.id == payload.action_id, Action.merchant_id == merchant_id)
        .with_for_update()
    ).scalar_one_or_none()
    if action is None:
        raise NotFoundError("Action not found")

    # Idempotency / duplicate requests: an action that has already been executed is simply
    # returned as-is -- never re-executed, never double-counted against spend/outreach limits,
    # and (for a real PAYMENT_RECOVERY action) never re-calls Razorpay to create a second link.
    if action.status == ActionExecutionStatus.EXECUTED:
        return action

    if action.status not in EXECUTABLE_STATUSES:
        raise InvalidActionStateError(f"Action is in status '{action.status.value}' and cannot be executed.")

    if action.mode == ExecutionMode.LIVE and action.action_type not in LIVE_CAPABLE_ACTION_TYPES:
        raise UnsupportedExecutionModeError(
            f"LIVE execution mode is not supported for action_type={action.action_type.value!r}."
        )

    already_approved = action.approved_by is not None
    if action.status == ActionExecutionStatus.REQUIRES_REVIEW and not already_approved:
        if not payload.approved_by:
            raise RequiresApprovalError(
                "This action requires manual approval before it can be executed. Provide approved_by."
            )
        action.approved_by = payload.approved_by
        action.approved_at = datetime.now(timezone.utc)
        already_approved = True

    # Mandatory policy RE-evaluation immediately before execution, against the CURRENT policy and
    # CURRENT action history -- never trusts the decision made at preview time.
    policy = _require_policy(db, merchant_id)
    customer_segment = None
    if action.customer_id is not None:
        customer = get_customer(db, merchant_id, action.customer_id)
        customer_segment = customer.segment if customer else None

    action_input = ActionEvalInput(
        action_type=action.action_type,
        customer_id=action.customer_id,
        product_id=action.product_id,
        customer_segment=customer_segment,
        discount_percent=action.discount_percent,
        discount_amount=action.discount_amount,
        estimated_cost=action.estimated_cost,
        margin_percent=action.margin_percent,
    )
    context = load_policy_context(db, merchant_id)
    result = evaluate(policy, context, action_input)
    action.decision = result.decision
    action.decision_reasons = result.reasons
    action.policy_snapshot = result.policy_snapshot

    if result.decision == PolicyDecision.DENY:
        action.status = ActionExecutionStatus.DENIED
        db.commit()
        record_audit_log(
            db,
            merchant_id,
            actor_type=ActorType.SYSTEM,
            event_type="execution_denied_on_recheck",
            entity_type="action",
            entity_id=str(action.id),
            metadata={"reasons": result.reasons},
        )
        db.commit()
        raise PolicyViolationError(
            "Policy re-evaluation immediately before execution denied this action: "
            + "; ".join(result.reasons)
        )

    if result.decision == PolicyDecision.REQUIRES_REVIEW and not already_approved:
        action.status = ActionExecutionStatus.REQUIRES_REVIEW
        db.commit()
        raise RequiresApprovalError(
            "Policy re-evaluation immediately before execution now requires manual approval "
            "(merchant policy or history changed since preview). Provide approved_by."
        )

    if already_approved:
        action.status = ActionExecutionStatus.APPROVED
    db.flush()

    try:
        _attempt_execution(db, action, razorpay_adapter)
    except ActionExecutionError as exc:
        action.status = ActionExecutionStatus.FAILED
        action.failure_reason = str(exc)[:500]
        db.commit()
        record_audit_log(
            db,
            merchant_id,
            actor_type=ActorType.SYSTEM,
            event_type="action_execution_failed",
            entity_type="action",
            entity_id=str(action.id),
            metadata={"error": str(exc)[:500]},
        )
        db.commit()
        db.refresh(action)
        return action

    action.status = ActionExecutionStatus.EXECUTED
    action.executed_at = datetime.now(timezone.utc)
    db.commit()

    record_audit_log(
        db,
        merchant_id,
        actor_type=ActorType.SYSTEM,
        event_type="action_executed",
        entity_type="action",
        entity_id=str(action.id),
        metadata={
            "mode": action.mode.value,
            "estimated_cost": str(action.estimated_cost),
            "action_type": action.action_type.value,
            "provider_reference_id": action.provider_reference_id,
            "provider_status": action.provider_status,
        },
    )
    db.commit()
    db.refresh(action)
    return action


def list_actions(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    status: ActionExecutionStatus | None = None,
    action_type=None,
    customer_id: UUID | None = None,
) -> tuple[list[Action], int]:
    conditions = [Action.merchant_id == merchant_id]
    if status is not None:
        conditions.append(Action.status == status)
    if action_type is not None:
        conditions.append(Action.action_type == action_type)
    if customer_id is not None:
        conditions.append(Action.customer_id == customer_id)

    total = db.execute(select(func.count()).select_from(Action).where(*conditions)).scalar_one()
    stmt = (
        select(Action)
        .where(*conditions)
        .order_by(Action.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_action(db: Session, merchant_id: UUID, action_id: UUID) -> Action | None:
    stmt = select(Action).where(Action.merchant_id == merchant_id, Action.id == action_id)
    return db.execute(stmt).scalar_one_or_none()

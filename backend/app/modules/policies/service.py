"""Policy data access, scoped by merchant_id.

There is exactly one policy row per merchant (enforced by a unique
constraint on merchant_id at the database level). Reading is safe from
any router; actually evaluating a proposed action against a policy is
`app.modules.policies.engine.evaluate`, always fed a fresh
`PolicyContext` from `app.modules.policies.context.load_policy_context`.
"""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.policy import Policy
from app.modules.customers.service import get_customer
from app.modules.policies.context import load_policy_context
from app.modules.policies.engine import ActionEvalInput, PolicyEvaluationResult, evaluate


def get_policy(db: Session, merchant_id: UUID) -> Policy | None:
    stmt = select(Policy).where(Policy.merchant_id == merchant_id)
    return db.execute(stmt).scalar_one_or_none()


def get_policy_by_id(db: Session, merchant_id: UUID, policy_id: UUID) -> Policy | None:
    stmt = select(Policy).where(Policy.merchant_id == merchant_id, Policy.id == policy_id)
    return db.execute(stmt).scalar_one_or_none()


class InvalidPolicyRequestError(AppError):
    def __init__(self, message: str):
        super().__init__(code="INVALID_POLICY_REQUEST", message=message, status_code=400)


def resolve_action_eval_input(
    db: Session,
    merchant_id: UUID,
    *,
    action_type,
    customer_id: UUID | None,
    product_id: UUID | None,
    customer_segment,
    discount_percent,
    discount_amount,
    estimated_cost,
    margin_percent,
) -> ActionEvalInput:
    """
    Builds the engine's `ActionEvalInput` from raw request fields,
    resolving `customer_id`/`product_id` against REAL, merchant-scoped
    rows (never trusting a client-supplied segment when a real customer
    is available, and never silently accepting a customer/product id
    belonging to another merchant or nobody at all).
    """
    resolved_segment = customer_segment
    if customer_id is not None:
        customer = get_customer(db, merchant_id, customer_id)
        if customer is None:
            raise InvalidPolicyRequestError(f"customer_id {customer_id} does not belong to this merchant.")
        resolved_segment = customer.segment

    if product_id is not None:
        from app.modules.products.service import get_product

        product = get_product(db, merchant_id, product_id)
        if product is None:
            raise InvalidPolicyRequestError(f"product_id {product_id} does not belong to this merchant.")

    return ActionEvalInput(
        action_type=action_type,
        customer_id=customer_id,
        product_id=product_id,
        customer_segment=resolved_segment,
        discount_percent=discount_percent,
        discount_amount=discount_amount,
        estimated_cost=estimated_cost,
        margin_percent=margin_percent,
    )


def simulate(
    db: Session,
    merchant_id: UUID,
    policy: Policy,
    action_input: ActionEvalInput,
) -> PolicyEvaluationResult:
    context = load_policy_context(db, merchant_id)
    return evaluate(policy, context, action_input)

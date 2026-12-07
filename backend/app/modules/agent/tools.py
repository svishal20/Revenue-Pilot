"""
The agent's tool implementations. Every function here:
  - accepts `db: Session, merchant_id: UUID` plus tool-specific args
  - takes merchant_id ONLY from the server-side caller (never from LLM
    arguments -- see tool_registry.execute_tool, which injects it
    separately and never accepts it as a callable argument name)
  - validates its own arguments, raising InvalidToolArgumentsError on
    bad input
  - returns a JSON-safe dict (via context.serialize_for_llm)
  - never raises for a simple "not found" -- returns {"found": False, ...}
    so the LLM can respond gracefully instead of the whole tool call
    erroring out
  - never returns secrets, password hashes, or internal credentials
    (none of the underlying services expose those in the first place --
    see the Phase 3 schemas, which already exclude password_hash,
    idempotency_key, raw_webhook_ref, etc.)
"""
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.enums import PaymentStatus, PolicyActionType
from app.modules.agent.exceptions import InvalidToolArgumentsError
from app.modules.analytics import abandoned_carts as abandoned_carts_analytics
from app.modules.analytics import customers as customers_analytics
from app.modules.analytics import products as products_analytics
from app.modules.analytics import revenue as revenue_analytics
from app.modules.analytics import signals as signals_analytics
from app.modules.analytics import trends as trends_analytics
from app.modules.analytics.periods import resolve_period
from app.modules.customers import service as customers_service
from app.modules.dashboard import service as dashboard_service
from app.modules.opportunities import service as opportunities_service
from app.modules.opportunities.detection import run_detection
from app.modules.payments import recovery as payments_recovery
from app.modules.payments import service as payments_service
from app.modules.policies import service as policies_service
from app.modules.policies.engine import ActionEvalInput
from app.modules.products import service as products_service
from app.schemas.common import PaginationParams

VALID_PERIODS = ("7d", "30d", "90d")
VALID_GRANULARITIES = ("day", "week", "month")


def _validate_period(tool_name: str, period: str) -> str:
    if period not in VALID_PERIODS:
        raise InvalidToolArgumentsError(tool_name, f"period must be one of {VALID_PERIODS}, got {period!r}")
    return period


def _validate_granularity(tool_name: str, granularity: str) -> str:
    if granularity not in VALID_GRANULARITIES:
        raise InvalidToolArgumentsError(
            tool_name, f"granularity must be one of {VALID_GRANULARITIES}, got {granularity!r}"
        )
    return granularity


def _parse_uuid(tool_name: str, field_name: str, value: Any) -> UUID:
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError) as exc:
        raise InvalidToolArgumentsError(tool_name, f"{field_name} must be a valid UUID, got {value!r}") from exc


def _resolve(period: str):
    return resolve_period(period=period, start_date=None, end_date=None)


def _clamp_limit(value: Any, default: int = 10, max_value: int = 20) -> int:
    try:
        n = int(value) if value is not None else default
    except (ValueError, TypeError):
        n = default
    return max(1, min(n, max_value))


# ---------------- Tool implementations ----------------

def get_dashboard_summary(db: Session, merchant_id: UUID, **kwargs) -> dict:
    summary = dashboard_service.get_dashboard_summary(db, merchant_id)
    data = summary.model_dump()
    # Trim recent_orders to the fields actually useful for reasoning --
    # the full display schema (discount/shipping/tax breakdown, currency,
    # etc.) is dashboard-UI detail, not something the agent needs to see.
    data["recent_orders"] = [
        {"id": o["id"], "status": o["status"], "total": o["total"], "created_at": o["created_at"]}
        for o in data["recent_orders"][:5]
    ]
    return data


def get_revenue_analytics(db: Session, merchant_id: UUID, period: str = "30d", **kwargs) -> dict:
    period = _validate_period("get_revenue_analytics", period)
    resolved = _resolve(period)
    summary = revenue_analytics.get_revenue_summary(db, merchant_id, resolved)
    return {"period": period, **summary}


def get_customer_analytics(db: Session, merchant_id: UUID, period: str = "30d", **kwargs) -> dict:
    period = _validate_period("get_customer_analytics", period)
    resolved = _resolve(period)
    summary = customers_analytics.get_customer_summary(db, merchant_id, resolved)
    return {"period": period, **summary}


def get_product_analytics(db: Session, merchant_id: UUID, period: str = "30d", limit: int = 10, **kwargs) -> dict:
    period = _validate_period("get_product_analytics", period)
    limit = _clamp_limit(limit)
    resolved = _resolve(period)
    return {
        "period": period,
        "top_by_revenue": products_analytics.get_top_products_by_revenue(db, merchant_id, resolved, limit),
        "top_by_units": products_analytics.get_top_products_by_units(db, merchant_id, resolved, limit),
        "lowest_performing": products_analytics.get_lowest_performing_products(db, merchant_id, resolved, limit),
        "average_selling_price": products_analytics.get_average_selling_price(db, merchant_id, resolved),
        "cross_sell_pairs": products_analytics.get_top_cross_sell_pairs(db, merchant_id, limit),
    }


def get_opportunities(
    db: Session, merchant_id: UUID,
    priority: str | None = None, type: str | None = None, status: str | None = None,
    limit: int = 10, **kwargs,
) -> dict:
    from app.models.enums import ActionStatus, OpportunityPriority, OpportunityType

    run_detection(db, merchant_id)  # keep opportunities fresh before answering

    limit = _clamp_limit(limit)
    priority_enum = type_enum = status_enum = None
    try:
        if priority:
            priority_enum = OpportunityPriority(priority.lower())
        if type:
            type_enum = OpportunityType(type.lower())
        if status:
            status_enum = ActionStatus[status.upper()]
    except (ValueError, KeyError) as exc:
        raise InvalidToolArgumentsError("get_opportunities", str(exc)) from exc

    pagination = PaginationParams(page=1, page_size=limit)
    items, total = opportunities_service.list_opportunities(
        db, merchant_id, pagination, type=type_enum, status=status_enum, priority=priority_enum,
    )
    return {
        "total_matching": total,
        "opportunities": [
            {
                "id": o.id, "type": o.type, "title": o.title, "priority": o.priority,
                "priority_score": o.priority_score, "confidence": o.confidence,
                "estimated_revenue": o.estimated_revenue, "status": o.status,
                "reasoning": o.reasoning,
            }
            for o in items
        ],
    }


def get_opportunity_detail(db: Session, merchant_id: UUID, opportunity_id: Any = None, **kwargs) -> dict:
    if opportunity_id is None:
        raise InvalidToolArgumentsError("get_opportunity_detail", "opportunity_id is required")
    opp_id = _parse_uuid("get_opportunity_detail", "opportunity_id", opportunity_id)
    opp = opportunities_service.get_opportunity(db, merchant_id, opp_id)
    if opp is None:
        return {"found": False, "opportunity_id": str(opp_id)}
    return {
        "found": True,
        "id": opp.id, "type": opp.type, "title": opp.title, "priority": opp.priority,
        "priority_score": opp.priority_score, "confidence": opp.confidence,
        "estimated_revenue": opp.estimated_revenue, "estimated_cost": opp.estimated_cost,
        "estimated_roi": opp.estimated_roi, "reasoning": opp.reasoning, "status": opp.status,
        "risk_level": opp.risk_level, "recommended_action": opp.recommended_action,
        "supporting_metrics": opp.supporting_metrics, "evidence": opp.evidence,
        "affected_customer_ids": opp.affected_customer_ids, "affected_product_ids": opp.affected_product_ids,
    }


def get_customer_details(db: Session, merchant_id: UUID, customer_id: Any = None, **kwargs) -> dict:
    if customer_id is None:
        raise InvalidToolArgumentsError("get_customer_details", "customer_id is required")
    cid = _parse_uuid("get_customer_details", "customer_id", customer_id)
    customer = customers_service.get_customer(db, merchant_id, cid)
    if customer is None:
        return {"found": False, "customer_id": str(cid)}
    return {
        "found": True,
        "id": customer.id, "name": customer.name, "email": customer.email,
        "segment": customer.segment, "lifetime_value": customer.lifetime_value,
        "first_order_at": customer.first_order_at, "last_order_at": customer.last_order_at,
    }


def get_customer_orders(db: Session, merchant_id: UUID, customer_id: Any = None, limit: int = 10, **kwargs) -> dict:
    if customer_id is None:
        raise InvalidToolArgumentsError("get_customer_orders", "customer_id is required")
    cid = _parse_uuid("get_customer_orders", "customer_id", customer_id)
    customer = customers_service.get_customer(db, merchant_id, cid)
    if customer is None:
        return {"found": False, "customer_id": str(cid)}

    limit = _clamp_limit(limit)
    pagination = PaginationParams(page=1, page_size=limit)
    orders, total = customers_service.list_customer_orders(db, merchant_id, cid, pagination)
    return {
        "found": True,
        "customer_id": str(cid),
        "total_orders": total,
        "orders": [
            {"id": o.id, "status": o.status, "total": o.total, "created_at": o.created_at}
            for o in orders
        ],
    }


def get_product_details(db: Session, merchant_id: UUID, product_id: Any = None, **kwargs) -> dict:
    if product_id is None:
        raise InvalidToolArgumentsError("get_product_details", "product_id is required")
    pid = _parse_uuid("get_product_details", "product_id", product_id)
    product = products_service.get_product(db, merchant_id, pid)
    if product is None:
        return {"found": False, "product_id": str(pid)}
    return {
        "found": True,
        "id": product.id, "name": product.name, "category": product.category,
        "price": product.price, "inventory": product.inventory,
        "margin_band": product.margin_band, "is_active": product.is_active,
    }


def get_product_performance(db: Session, merchant_id: UUID, product_id: Any = None, **kwargs) -> dict:
    if product_id is None:
        raise InvalidToolArgumentsError("get_product_performance", "product_id is required")
    pid = _parse_uuid("get_product_performance", "product_id", product_id)
    product = products_service.get_product(db, merchant_id, pid)
    if product is None:
        return {"found": False, "product_id": str(pid)}
    perf = products_service.get_product_performance(db, merchant_id, pid)
    return {"found": True, **perf.model_dump()}


def get_related_products(db: Session, merchant_id: UUID, product_id: Any = None, **kwargs) -> dict:
    if product_id is None:
        raise InvalidToolArgumentsError("get_related_products", "product_id is required")
    pid = _parse_uuid("get_related_products", "product_id", product_id)
    product = products_service.get_product(db, merchant_id, pid)
    if product is None:
        return {"found": False, "product_id": str(pid)}
    relations = products_service.list_related_products(db, merchant_id, pid)
    return {
        "found": True,
        "product_id": str(pid),
        "related_products": [
            {
                "product_id": r.related_product_id, "name": r.related_product.name,
                "relation_type": r.relation_type, "strength_score": r.strength_score,
            }
            for r in relations
        ],
    }


def get_abandoned_cart_summary(db: Session, merchant_id: UUID, period: str = "30d", **kwargs) -> dict:
    period = _validate_period("get_abandoned_cart_summary", period)
    resolved = _resolve(period)
    summary = abandoned_carts_analytics.get_abandoned_cart_summary(db, merchant_id, resolved)
    age_buckets = abandoned_carts_analytics.get_abandoned_cart_age_buckets(db, merchant_id)
    return {"period": period, **summary, "age_buckets": age_buckets}


def get_growth_signals(db: Session, merchant_id: UUID, period: str = "30d", **kwargs) -> dict:
    period = _validate_period("get_growth_signals", period)
    resolved = _resolve(period)
    signals = signals_analytics.generate_growth_signals(db, merchant_id, resolved)
    # Full per-signal evidence (which can be verbose across many signals)
    # is available in detail via get_opportunity_detail for the
    # corresponding persisted opportunity -- this summary keeps each
    # signal to its essential fields so the combined result stays a
    # reasonable size for the LLM to read.
    trimmed = [
        {
            "type": s["type"], "title": s["title"], "description": s["description"],
            "priority": s["priority"], "confidence": s["confidence"],
            "estimated_revenue_impact": s["estimated_revenue_impact"],
        }
        for s in signals
    ]
    return {"period": period, "signal_count": len(signals), "signals": trimmed}


def get_revenue_trends(db: Session, merchant_id: UUID, period: str = "30d", granularity: str = "day", **kwargs) -> dict:
    period = _validate_period("get_revenue_trends", period)
    granularity = _validate_granularity("get_revenue_trends", granularity)
    resolved = _resolve(period)
    trends = trends_analytics.get_trends(db, merchant_id, resolved, granularity)
    return {"period": period, "granularity": granularity, **trends}


# ---------------- Phase 12: AI Revenue Recovery tools ----------------
# All four functions below are READ-ONLY (propose_recovery_action reads
# the real Policy Engine's decision but never persists an Action row or
# calls Razorpay). The agent has no tool that creates, approves, or
# executes anything -- see app/modules/agent/tool_registry.py and the
# README's "AI Revenue Recovery Agent" section for the full security
# argument.

def get_failed_payments(db: Session, merchant_id: UUID, limit: int = 10, **kwargs) -> dict:
    """Recent FAILED payments -- the raw revenue-leakage pool this
    merchant's failed transactions represent."""
    limit = _clamp_limit(limit)
    payments = payments_service.list_failed_payments(db, merchant_id, limit)
    results = []
    for p in payments:
        order = p.order
        customer = order.customer if order is not None else None
        results.append({
            "payment_id": p.id,
            "order_id": p.order_id,
            "amount": p.amount,
            "failed_at": p.created_at,
            "customer_id": customer.id if customer else None,
            "customer_name": customer.name if customer else None,
            "customer_segment": customer.segment if customer else None,
            "customer_lifetime_value": customer.lifetime_value if customer else None,
        })
    total_failed_value = sum((p.amount for p in payments), Decimal("0"))
    return {"total_failed": len(results), "total_failed_value": total_failed_value, "failed_payments": results}


def get_payment_history(db: Session, merchant_id: UUID, customer_id: Any = None, limit: int = 10, **kwargs) -> dict:
    """A specific customer's payment attempts across all statuses --
    shows patterns like repeated failures a single order/customer
    summary would not surface."""
    if customer_id is None:
        raise InvalidToolArgumentsError("get_payment_history", "customer_id is required")
    cid = _parse_uuid("get_payment_history", "customer_id", customer_id)
    customer = customers_service.get_customer(db, merchant_id, cid)
    if customer is None:
        return {"found": False, "customer_id": str(cid)}

    limit = _clamp_limit(limit)
    payments = payments_service.list_customer_payments(db, merchant_id, cid, limit)
    return {
        "found": True,
        "customer_id": str(cid),
        "payments": [
            {"payment_id": p.id, "order_id": p.order_id, "status": p.status, "amount": p.amount,
             "created_at": p.created_at}
            for p in payments
        ],
    }


def get_recovery_opportunities(db: Session, merchant_id: UUID, limit: int = 10, **kwargs) -> dict:
    """Ranked failed-payment recovery candidates (see
    app/modules/payments/recovery.py for the deterministic scoring
    formula -- NOT an LLM output, NOT a probability of recovery)."""
    limit = _clamp_limit(limit)
    candidates = payments_recovery.get_recovery_candidates(db, merchant_id, limit)
    return {
        "total_candidates": len(candidates),
        "recovery_opportunities": [
            {
                "payment_id": c.payment_id, "order_id": c.order_id, "customer_id": c.customer_id,
                "customer_name": c.customer_name, "customer_segment": c.customer_segment,
                "customer_lifetime_value": c.customer_lifetime_value,
                "failed_amount": c.amount, "failed_at": c.failed_at,
                "recovery_score": c.recovery_score,
            }
            for c in candidates
        ],
        "note": "recovery_score is a deterministic ranking heuristic (value + recency), not a probability "
                "or guarantee of actual recovery.",
    }


def propose_recovery_action(
    db: Session, merchant_id: UUID, payment_id: Any = None,
    discount_percent: Any = "0", discount_amount: Any = "0", rationale: Any = "", **kwargs,
) -> dict:
    """
    Validates a hypothetical PAYMENT_RECOVERY action against this
    merchant's REAL current Policy (the exact same
    app.modules.policies.engine.evaluate used by
    POST /api/policies/simulate and the Phase 8 execution engine) and
    returns a structured decision. NEVER persists an Action row, NEVER
    calls Razorpay, NEVER modifies the payment -- this is a preview
    only. Creating and executing the real recovery action requires an
    explicit, separate merchant action through the Actions/Opportunities
    UI (POST /api/execution/preview then /execute), never this tool.
    """
    if payment_id is None:
        raise InvalidToolArgumentsError("propose_recovery_action", "payment_id is required")
    pid = _parse_uuid("propose_recovery_action", "payment_id", payment_id)

    payment = payments_service.get_payment(db, merchant_id, pid)
    if payment is None:
        return {"found": False, "payment_id": str(pid)}

    if payment.status != PaymentStatus.FAILED:
        return {
            "found": True, "valid": False, "payment_id": str(pid),
            "reason": (
                f"Payment is currently in status '{payment.status.value}', not 'failed' -- only a "
                "failed payment can be proposed for recovery."
            ),
        }

    try:
        discount_percent_dec = Decimal(str(discount_percent))
        discount_amount_dec = Decimal(str(discount_amount))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise InvalidToolArgumentsError(
            "propose_recovery_action", "discount_percent/discount_amount must be numeric"
        ) from exc
    if not discount_percent_dec.is_finite() or not discount_amount_dec.is_finite():
        raise InvalidToolArgumentsError("propose_recovery_action", "discount_percent/discount_amount must be finite")

    policy = policies_service.get_policy(db, merchant_id)
    if policy is None:
        return {"found": True, "valid": False, "payment_id": str(pid),
                 "reason": "No policy is configured for this merchant."}

    order = payment.order
    customer = order.customer if order is not None else None

    action_input = ActionEvalInput(
        action_type=PolicyActionType.PAYMENT_RECOVERY,
        customer_id=customer.id if customer else None,
        product_id=None,
        customer_segment=customer.segment if customer else None,
        discount_percent=discount_percent_dec,
        discount_amount=discount_amount_dec,
        estimated_cost=discount_amount_dec,
        margin_percent=None,
    )
    result = policies_service.simulate(db, merchant_id, policy, action_input)

    expected_recovery = payments_recovery.compute_recovery_charge_amount(
        payment.amount, discount_percent_dec, discount_amount_dec
    )

    return {
        "found": True,
        "valid": True,
        "action_type": PolicyActionType.PAYMENT_RECOVERY.value,
        "payment_id": str(pid),
        "order_id": str(payment.order_id),
        "customer_id": str(customer.id) if customer else None,
        "customer_name": customer.name if customer else None,
        "customer_segment": customer.segment.value if customer else None,
        "customer_lifetime_value": customer.lifetime_value if customer else None,
        "failed_amount": payment.amount,
        "discount_percent": discount_percent_dec,
        "discount_amount": discount_amount_dec,
        "expected_recovery": expected_recovery,
        "policy_decision": result.decision.value,
        "policy_reasons": result.reasons,
        "rationale": str(rationale)[:1000] if rationale else None,
        "note": (
            "This is a VALIDATED PROPOSAL only -- nothing has been created, approved, or executed. "
            "expected_recovery is an estimate, not guaranteed revenue, until an actual recovery action "
            "is created, approved if required, executed, and confirmed by a Razorpay webhook."
        ),
    }

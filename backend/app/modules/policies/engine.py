"""
Phase 7 deterministic Policy Engine.

This is the ONE place a proposed growth action is checked against a
merchant's guardrails. No LLM, no randomness, no network call -- given
the same `Policy` row, the same `PolicyContext` snapshot, and the same
`ActionEvalInput`, `evaluate` always returns the exact same decision
and reasons. Both the Phase 7 `/api/policies/simulate` endpoint (a
what-if sandbox) and the Phase 8 execution engine's preview/execute
endpoints call this same function -- there is exactly one rule
implementation, never two copies that could drift.

Every rule below independently contributes at most one DENY reason;
ALL applicable violations are collected and returned together (never
short-circuited on the first one), so a caller always learns every
guardrail a proposed action breaks in one evaluation.

Decision precedence:
  1. Any DENY reason present  -> DENY (even if `approval_required` is
     also true -- a hard guardrail violation is never merely "needs
     review", it is refused outright).
  2. No DENY reason AND `policy.approval_required` -> REQUIRES_REVIEW.
  3. No DENY reason AND approval not required        -> ALLOW.
"""
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from app.models.enums import CustomerSegment, PolicyActionType, PolicyDecision
from app.models.policy import Policy
from app.modules.policies.context import PolicyContext
from app.modules.policies.exceptions import check_action_type_exception


@dataclass(frozen=True)
class ActionEvalInput:
    """
    The proposed action, reduced to exactly the fields the deterministic
    rules below need. Built by the Phase 7 simulate router and the
    Phase 8 execution service from their own (differently-shaped)
    request schemas -- this dataclass is the shared contract between
    them and the engine.
    """
    action_type: PolicyActionType
    customer_id: UUID | None = None
    product_id: UUID | None = None
    customer_segment: CustomerSegment | None = None
    discount_percent: Decimal = Decimal("0")
    discount_amount: Decimal = Decimal("0")
    estimated_cost: Decimal = Decimal("0")
    margin_percent: Decimal | None = None


@dataclass(frozen=True)
class PolicyEvaluationResult:
    decision: PolicyDecision
    reasons: list[str]
    policy_snapshot: dict
    rule_trace: dict[str, bool]  # rule name -> True if that rule was VIOLATED, for observability/tests


def _policy_snapshot(policy: Policy) -> dict:
    """The exact guardrail values evaluated against, frozen at decision time."""
    return {
        "policy_id": str(policy.id),
        "max_discount_percent": str(policy.max_discount_percent),
        "max_discount_amount": str(policy.max_discount_amount),
        "min_margin_percent": str(policy.min_margin_percent),
        "max_transaction_amount": str(policy.max_transaction_amount),
        "daily_budget": str(policy.daily_budget),
        "monthly_budget": str(policy.monthly_budget),
        "allowed_segments": list(policy.allowed_segments or []),
        "cooldown_hours": policy.cooldown_hours,
        "max_outreach_attempts": policy.max_outreach_attempts,
        "approval_required": policy.approval_required,
        "allowed_actions": list(policy.allowed_actions or []),
        "blocked_actions": list(policy.blocked_actions or []),
    }


def evaluate(
    policy: Policy,
    context: PolicyContext,
    action: ActionEvalInput,
) -> PolicyEvaluationResult:
    reasons: list[str] = []
    rule_trace: dict[str, bool] = {}

    def violate(rule: str, reason: str) -> None:
        rule_trace[rule] = True
        reasons.append(reason)

    # 1. Action-type exceptions (allowlist / blocklist).
    exception_reason = check_action_type_exception(policy, action.action_type)
    if exception_reason:
        violate("action_type_exception", exception_reason)
    else:
        rule_trace["action_type_exception"] = False

    # 2. Maximum discount percent.
    if action.discount_percent > policy.max_discount_percent:
        violate(
            "max_discount_percent",
            f"Discount of {action.discount_percent}% exceeds the policy maximum of "
            f"{policy.max_discount_percent}%.",
        )
    else:
        rule_trace["max_discount_percent"] = False

    # 3. Maximum discount amount.
    if action.discount_amount > policy.max_discount_amount:
        violate(
            "max_discount_amount",
            f"Discount amount of {action.discount_amount} exceeds the policy maximum of "
            f"{policy.max_discount_amount}.",
        )
    else:
        rule_trace["max_discount_amount"] = False

    # 4. Minimum margin percent -- only checked when the caller supplied a
    #    projected margin (there is no real per-unit cost data to derive
    #    it from automatically; skipping rather than fabricating a value).
    if action.margin_percent is not None and action.margin_percent < policy.min_margin_percent:
        violate(
            "min_margin_percent",
            f"Projected margin of {action.margin_percent}% is below the policy minimum of "
            f"{policy.min_margin_percent}%.",
        )
    else:
        rule_trace["min_margin_percent"] = False

    # 5. Maximum per-transaction amount.
    if action.estimated_cost > policy.max_transaction_amount:
        violate(
            "max_transaction_amount",
            f"Estimated cost of {action.estimated_cost} exceeds the policy per-transaction maximum of "
            f"{policy.max_transaction_amount}.",
        )
    else:
        rule_trace["max_transaction_amount"] = False

    # 6. Daily budget -- today's already-EXECUTED spend plus this action.
    projected_daily = context.spent_today + action.estimated_cost
    if projected_daily > policy.daily_budget:
        violate(
            "daily_budget",
            f"Projected today's spend of {projected_daily} (already spent {context.spent_today} + "
            f"{action.estimated_cost}) exceeds the daily budget of {policy.daily_budget}.",
        )
    else:
        rule_trace["daily_budget"] = False

    # 7. Monthly budget -- this month's already-EXECUTED spend plus this action.
    projected_monthly = context.spent_this_month + action.estimated_cost
    if projected_monthly > policy.monthly_budget:
        violate(
            "monthly_budget",
            f"Projected month-to-date spend of {projected_monthly} (already spent "
            f"{context.spent_this_month} + {action.estimated_cost}) exceeds the monthly budget of "
            f"{policy.monthly_budget}.",
        )
    else:
        rule_trace["monthly_budget"] = False

    # 8. Customer segment restriction -- empty allowed_segments means no restriction.
    allowed_segments = policy.allowed_segments or []
    if allowed_segments and action.customer_segment is not None:
        if action.customer_segment.value not in allowed_segments:
            violate(
                "customer_segment",
                f"Customer segment '{action.customer_segment.value}' is not in this merchant's "
                f"allowed segment list {allowed_segments}.",
            )
        else:
            rule_trace["customer_segment"] = False
    else:
        rule_trace["customer_segment"] = False

    # 9. Cooldown -- time since this customer's last EXECUTED action of the same type.
    last_action_at = context.last_action_for(action.customer_id, action.action_type)
    if last_action_at is not None:
        elapsed_hours = (context.as_of - last_action_at).total_seconds() / 3600.0
        if elapsed_hours < policy.cooldown_hours:
            violate(
                "cooldown",
                f"Customer was last targeted with '{action.action_type.value}' "
                f"{elapsed_hours:.1f}h ago; policy requires a {policy.cooldown_hours}h cooldown.",
            )
        else:
            rule_trace["cooldown"] = False
    else:
        rule_trace["cooldown"] = False

    # 10. Outreach attempt limit -- all-time count of EXECUTED actions of this type for this customer.
    outreach_count = context.outreach_count_for(action.customer_id, action.action_type)
    if outreach_count >= policy.max_outreach_attempts:
        violate(
            "max_outreach_attempts",
            f"Maximum outreach attempts reached: customer has already been targeted with "
            f"'{action.action_type.value}' {outreach_count} time(s); policy allows at most "
            f"{policy.max_outreach_attempts} outreach attempt(s).",
        )
    else:
        rule_trace["max_outreach_attempts"] = False

    if reasons:
        decision = PolicyDecision.DENY
    elif policy.approval_required:
        decision = PolicyDecision.REQUIRES_REVIEW
        reasons = ["This merchant's policy requires manual approval for every action."]
    else:
        decision = PolicyDecision.ALLOW
        reasons = ["Action satisfies all policy guardrails."]

    return PolicyEvaluationResult(
        decision=decision,
        reasons=reasons,
        policy_snapshot=_policy_snapshot(policy),
        rule_trace=rule_trace,
    )

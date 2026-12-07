"""
The tool registry: the ONLY bridge between the LLM and RevenuePilot's
data. This is where the security boundary actually lives.

CRITICAL: no tool's parameter schema below includes `merchant_id` (or
any field name that could be mistaken for one). `execute_tool` also
explicitly drops a `merchant_id` key from LLM-supplied arguments if one
ever appears, and injects the REAL merchant_id itself, sourced only
from the server-side caller (ultimately app.core.demo_auth). Even a
successfully "jailbroken" LLM that decides to ask for another
merchant's data has no parameter through which to express that request
-- there is no code path from LLM output to a merchant_id value.

Arguments are also allowlist-filtered per tool (only declared
parameter names are passed through), so an LLM can't smuggle unexpected
keyword arguments into a tool function.
"""
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.agent import tools
from app.modules.agent.context import bound_tool_result, serialize_for_llm
from app.modules.agent.exceptions import (
    InvalidToolArgumentsError,
    ToolExecutionError,
    UnknownToolError,
)

# name -> (callable, JSON-schema "parameters" object for the LLM, description)
_PERIOD_ENUM = {"type": "string", "enum": ["7d", "30d", "90d"], "description": "Analysis window."}
_GRANULARITY_ENUM = {"type": "string", "enum": ["day", "week", "month"]}
_LIMIT_PROP = {"type": "integer", "description": "Max items to return (1-20).", "minimum": 1, "maximum": 20}

TOOL_DEFINITIONS: dict[str, dict] = {
    "get_dashboard_summary": {
        "description": "Get the merchant's current overall dashboard summary: revenue, orders, customers, top products, recent activity.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "get_revenue_analytics": {
        "description": "Get revenue summary and growth vs. the previous period for a given time window.",
        "parameters": {"type": "object", "properties": {"period": _PERIOD_ENUM}, "required": []},
    },
    "get_customer_analytics": {
        "description": "Get customer metrics: new/repeat/active/inactive counts, purchase frequency, average lifetime value, high-value and at-risk customer counts.",
        "parameters": {"type": "object", "properties": {"period": _PERIOD_ENUM}, "required": []},
    },
    "get_product_analytics": {
        "description": "Get product performance metrics: top products by revenue/units, lowest performers, average selling price, cross-sell pairs.",
        "parameters": {
            "type": "object",
            "properties": {"period": _PERIOD_ENUM, "limit": _LIMIT_PROP},
            "required": [],
        },
    },
    "get_opportunities": {
        "description": "List the merchant's current detected growth opportunities, optionally filtered by priority/type/status.",
        "parameters": {
            "type": "object",
            "properties": {
                "priority": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                "type": {
                    "type": "string",
                    "enum": ["abandoned_cart", "reactivation", "cross_sell", "upsell", "bundle",
                             "declining_product", "strong_product", "revenue_growth", "revenue_decline"],
                },
                "status": {
                    "type": "string",
                    "enum": ["discovered", "analyzing", "recommended", "awaiting_approval", "approved",
                             "policy_validated", "executing", "executed", "measuring", "completed",
                             "rejected", "blocked", "failed", "retry_pending", "cancelled"],
                },
                "limit": _LIMIT_PROP,
            },
            "required": [],
        },
    },
    "get_opportunity_detail": {
        "description": "Get full detail for one specific opportunity by its ID, including evidence and recommended action.",
        "parameters": {
            "type": "object",
            "properties": {"opportunity_id": {"type": "string", "description": "The opportunity's UUID."}},
            "required": ["opportunity_id"],
        },
    },
    "get_customer_details": {
        "description": "Get details for one specific customer by their ID.",
        "parameters": {
            "type": "object",
            "properties": {"customer_id": {"type": "string", "description": "The customer's UUID."}},
            "required": ["customer_id"],
        },
    },
    "get_customer_orders": {
        "description": "Get a specific customer's order history.",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "The customer's UUID."},
                "limit": _LIMIT_PROP,
            },
            "required": ["customer_id"],
        },
    },
    "get_product_details": {
        "description": "Get details for one specific product by its ID.",
        "parameters": {
            "type": "object",
            "properties": {"product_id": {"type": "string", "description": "The product's UUID."}},
            "required": ["product_id"],
        },
    },
    "get_product_performance": {
        "description": "Get sales performance for one specific product: units sold, revenue, recent order trend.",
        "parameters": {
            "type": "object",
            "properties": {"product_id": {"type": "string", "description": "The product's UUID."}},
            "required": ["product_id"],
        },
    },
    "get_related_products": {
        "description": "Get products frequently related to (cross-sell/upsell/bundle with) a specific product.",
        "parameters": {
            "type": "object",
            "properties": {"product_id": {"type": "string", "description": "The product's UUID."}},
            "required": ["product_id"],
        },
    },
    "get_abandoned_cart_summary": {
        "description": "Get abandoned-cart metrics: count, total value, high-value carts, and how stale the backlog is.",
        "parameters": {"type": "object", "properties": {"period": _PERIOD_ENUM}, "required": []},
    },
    "get_growth_signals": {
        "description": "Get the raw deterministic growth signals computed from current data (the same signals opportunities are derived from).",
        "parameters": {"type": "object", "properties": {"period": _PERIOD_ENUM}, "required": []},
    },
    "get_revenue_trends": {
        "description": "Get a revenue/orders/new-customers time series for a period.",
        "parameters": {
            "type": "object",
            "properties": {"period": _PERIOD_ENUM, "granularity": _GRANULARITY_ENUM},
            "required": [],
        },
    },
    # ---------------- Phase 12: AI Revenue Recovery tools ----------------
    "get_failed_payments": {
        "description": (
            "Get the merchant's most recent FAILED payments (revenue leakage), each with the "
            "affected customer's name, segment, and lifetime value where known."
        ),
        "parameters": {"type": "object", "properties": {"limit": _LIMIT_PROP}, "required": []},
    },
    "get_payment_history": {
        "description": "Get one specific customer's payment attempts (all statuses, not just failed).",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "The customer's UUID."},
                "limit": _LIMIT_PROP,
            },
            "required": ["customer_id"],
        },
    },
    "get_recovery_opportunities": {
        "description": (
            "Get the merchant's failed payments ranked by a deterministic recovery-priority score "
            "(combining failed amount and how recently it failed) -- the best starting point for "
            "'what should I recover first' questions. The score is a ranking heuristic, not a "
            "probability of actual recovery."
        ),
        "parameters": {"type": "object", "properties": {"limit": _LIMIT_PROP}, "required": []},
    },
    "propose_recovery_action": {
        "description": (
            "Validate a hypothetical Razorpay payment-recovery action for one specific FAILED payment "
            "against the merchant's REAL current policy, and return the real policy decision "
            "(allow/deny/requires_review) plus an expected-recovery estimate. This is a preview/validation "
            "only -- it never creates, approves, or executes anything, and never calls Razorpay. Always "
            "call this before recommending a specific recovery action, so the recommendation reflects the "
            "actual policy decision rather than a guess."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "payment_id": {"type": "string", "description": "The FAILED payment's UUID to propose recovering."},
                "discount_percent": {
                    "type": "number",
                    "description": "Optional incentive discount percent (0-100) to offer as part of the recovery link. Default 0.",
                },
                "discount_amount": {
                    "type": "number",
                    "description": "Optional flat incentive discount amount to offer as part of the recovery link. Default 0.",
                },
                "rationale": {
                    "type": "string",
                    "description": "A short explanation of why this payment is worth recovering, for the audit trail.",
                },
            },
            "required": ["payment_id"],
        },
    },
}

_TOOL_FUNCTIONS = {
    "get_dashboard_summary": tools.get_dashboard_summary,
    "get_revenue_analytics": tools.get_revenue_analytics,
    "get_customer_analytics": tools.get_customer_analytics,
    "get_product_analytics": tools.get_product_analytics,
    "get_opportunities": tools.get_opportunities,
    "get_opportunity_detail": tools.get_opportunity_detail,
    "get_customer_details": tools.get_customer_details,
    "get_customer_orders": tools.get_customer_orders,
    "get_product_details": tools.get_product_details,
    "get_product_performance": tools.get_product_performance,
    "get_related_products": tools.get_related_products,
    "get_abandoned_cart_summary": tools.get_abandoned_cart_summary,
    "get_growth_signals": tools.get_growth_signals,
    "get_revenue_trends": tools.get_revenue_trends,
    "get_failed_payments": tools.get_failed_payments,
    "get_payment_history": tools.get_payment_history,
    "get_recovery_opportunities": tools.get_recovery_opportunities,
    "propose_recovery_action": tools.propose_recovery_action,
}

assert set(_TOOL_FUNCTIONS) == set(TOOL_DEFINITIONS)  # every tool has both a spec and an implementation


def get_tool_specs() -> list[dict]:
    """Returns the OpenAI-function-calling-shaped tool specs (name/description/parameters)."""
    return [
        {"name": name, "description": defn["description"], "parameters": defn["parameters"]}
        for name, defn in TOOL_DEFINITIONS.items()
    ]


def _allowed_arg_names(tool_name: str) -> set[str]:
    return set(TOOL_DEFINITIONS[tool_name]["parameters"]["properties"].keys())


def execute_tool(db: Session, merchant_id: UUID, tool_name: str, arguments: dict) -> dict:
    """
    Executes one tool call. merchant_id comes ONLY from the caller
    (never from `arguments`) -- any "merchant_id" key in `arguments` is
    dropped before the call, and arguments are further filtered to only
    the names each tool actually declares.
    """
    if tool_name not in _TOOL_FUNCTIONS:
        raise UnknownToolError(tool_name)

    if not isinstance(arguments, dict):
        raise InvalidToolArgumentsError(tool_name, "arguments must be a JSON object")

    allowed = _allowed_arg_names(tool_name)
    safe_args = {k: v for k, v in arguments.items() if k in allowed and k != "merchant_id"}

    func = _TOOL_FUNCTIONS[tool_name]
    try:
        result = func(db=db, merchant_id=merchant_id, **safe_args)
    except InvalidToolArgumentsError:
        raise
    except Exception as exc:  # noqa: BLE001 -- any other failure becomes a ToolExecutionError, never propagates raw
        raise ToolExecutionError(tool_name, str(exc)) from exc

    return bound_tool_result(serialize_for_llm(result))

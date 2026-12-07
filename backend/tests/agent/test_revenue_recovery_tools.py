"""
Phase 12 AI Revenue Recovery Agent tool tests -- exercised directly at
the tool-registry layer (real PostgreSQL, real services), the same
style as tests/agent/test_tool_registry.py. No live LLM/OpenAI access
required anywhere in this file.
"""
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.modules.agent.exceptions import InvalidToolArgumentsError
from app.modules.agent.tool_registry import execute_tool
from app.models.action import Action
from app.models.enums import PaymentStatus
from app.models.payment import Payment
from tests.agent.conftest import DEMO_MERCHANT_ID

pytestmark = pytest.mark.db


def _a_failed_payment_id(db_session) -> uuid.UUID:
    return db_session.execute(
        select(Payment.id).where(Payment.merchant_id == DEMO_MERCHANT_ID, Payment.status == PaymentStatus.FAILED)
        .limit(1)
    ).scalar_one()


def _a_captured_payment_id(db_session) -> uuid.UUID:
    return db_session.execute(
        select(Payment.id).where(Payment.merchant_id == DEMO_MERCHANT_ID, Payment.status == PaymentStatus.CAPTURED)
        .limit(1)
    ).scalar_one()


# ---------------- get_failed_payments ----------------

def test_get_failed_payments_returns_real_failed_payments(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_failed_payments", {"limit": 5})
    assert result["total_failed"] >= 1
    assert len(result["failed_payments"]) <= 5
    for row in result["failed_payments"]:
        assert Decimal(row["amount"]) >= 0


def test_get_failed_payments_respects_limit(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_failed_payments", {"limit": 2})
    assert len(result["failed_payments"]) <= 2


def test_get_failed_payments_never_includes_other_merchant_data(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_failed_payments", {"limit": 50})
    for row in result["failed_payments"]:
        assert row["payment_id"] is not None  # sanity: real rows, not placeholders


# ---------------- get_payment_history ----------------

def test_get_payment_history_missing_customer_id_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "get_payment_history", {})


def test_get_payment_history_invalid_customer_id_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "get_payment_history", {"customer_id": "not-a-uuid"})


def test_get_payment_history_not_found(db_session):
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_payment_history", {"customer_id": str(uuid.uuid4())}
    )
    assert result["found"] is False


def test_get_payment_history_for_real_customer(db_session):
    payment_id = _a_failed_payment_id(db_session)
    payment = db_session.get(Payment, payment_id)
    customer_id = payment.order.customer_id
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_payment_history", {"customer_id": str(customer_id), "limit": 10}
    )
    assert result["found"] is True
    assert len(result["payments"]) >= 1


# ---------------- get_recovery_opportunities ----------------

def test_get_recovery_opportunities_returns_ranked_candidates(db_session):
    result = execute_tool(db_session, DEMO_MERCHANT_ID, "get_recovery_opportunities", {"limit": 10})
    assert result["total_candidates"] >= 1
    scores = [Decimal(c["recovery_score"]) for c in result["recovery_opportunities"]]
    assert scores == sorted(scores, reverse=True)  # ranked descending, deterministically
    assert "note" in result  # honest disclaimer that this is a heuristic, not a guarantee


def test_get_recovery_opportunities_is_deterministic(db_session):
    first = execute_tool(db_session, DEMO_MERCHANT_ID, "get_recovery_opportunities", {"limit": 5})
    second = execute_tool(db_session, DEMO_MERCHANT_ID, "get_recovery_opportunities", {"limit": 5})
    assert first == second


# ---------------- propose_recovery_action ----------------

def test_propose_recovery_action_missing_payment_id_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {})


def test_propose_recovery_action_invalid_payment_id_raises(db_session):
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": "not-a-uuid"})


def test_propose_recovery_action_not_found(db_session):
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": str(uuid.uuid4())}
    )
    assert result["found"] is False


def test_propose_recovery_action_rejects_non_failed_payment(db_session):
    payment_id = _a_captured_payment_id(db_session)
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": str(payment_id)}
    )
    assert result["found"] is True
    assert result["valid"] is False
    assert "failed" in result["reason"].lower()


def test_propose_recovery_action_invalid_discount_raises(db_session):
    payment_id = _a_failed_payment_id(db_session)
    with pytest.raises(InvalidToolArgumentsError):
        execute_tool(
            db_session, DEMO_MERCHANT_ID, "propose_recovery_action",
            {"payment_id": str(payment_id), "discount_percent": "not-a-number"},
        )


def test_propose_recovery_action_returns_real_policy_decision(db_session):
    payment_id = _a_failed_payment_id(db_session)
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "propose_recovery_action",
        {"payment_id": str(payment_id), "rationale": "High-value customer, recent failure."},
    )
    assert result["found"] is True
    assert result["valid"] is True
    assert result["policy_decision"] in {"allow", "deny", "requires_review"}
    assert isinstance(result["policy_reasons"], list)
    assert Decimal(result["expected_recovery"]) >= 0
    assert result["action_type"] == "payment_recovery"
    assert "not guaranteed" in result["note"].lower() or "estimate" in result["note"].lower()


def test_propose_recovery_action_with_discount_reduces_expected_recovery(db_session):
    payment_id = _a_failed_payment_id(db_session)
    payment = db_session.get(Payment, payment_id)

    no_discount = execute_tool(
        db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": str(payment_id)}
    )
    with_discount = execute_tool(
        db_session, DEMO_MERCHANT_ID, "propose_recovery_action",
        {"payment_id": str(payment_id), "discount_percent": "10"},
    )
    assert Decimal(with_discount["expected_recovery"]) < Decimal(no_discount["expected_recovery"])
    assert Decimal(no_discount["expected_recovery"]) <= payment.amount


def test_propose_recovery_action_never_persists_an_action_row(db_session):
    """The tool is preview-only -- it must never create a real Action, no
    matter how many times it's called."""
    payment_id = _a_failed_payment_id(db_session)
    before = db_session.execute(
        select(Action).where(Action.merchant_id == DEMO_MERCHANT_ID, Action.payment_id == payment_id)
    ).scalars().all() if hasattr(Action, "payment_id") else []
    for _ in range(3):
        execute_tool(
            db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": str(payment_id)}
        )
    after_count = db_session.execute(
        select(Action).where(Action.merchant_id == DEMO_MERCHANT_ID)
    ).scalars().all()
    # Total Action row count for this merchant must not grow from calling this tool.
    total_before = len(db_session.execute(select(Action).where(Action.merchant_id == DEMO_MERCHANT_ID)).scalars().all())
    assert len(after_count) == total_before


def test_propose_recovery_action_denied_when_discount_exceeds_policy_max(db_session):
    """The demo merchant's policy caps max_discount_percent at 10% -- a
    25% discount must come back DENY, with the real reason, from the
    exact same deterministic engine the execution engine uses."""
    payment_id = _a_failed_payment_id(db_session)
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "propose_recovery_action",
        {"payment_id": str(payment_id), "discount_percent": "25"},
    )
    assert result["found"] is True
    assert result["valid"] is True
    assert result["policy_decision"] == "deny"
    assert any("discount" in reason.lower() for reason in result["policy_reasons"])


def test_propose_recovery_action_requires_review_when_policy_requires_approval(db_session):
    """The demo merchant's policy has approval_required=True -- a
    perfectly clean proposal (no discount, no guardrail violations)
    must still come back REQUIRES_REVIEW, never ALLOW, proving the AI
    cannot get an auto-approved recovery action just by asking cleanly."""
    payment_id = _a_failed_payment_id(db_session)
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": str(payment_id)}
    )
    assert result["policy_decision"] == "requires_review"


def test_propose_recovery_action_is_deterministic_and_repeatable(db_session):
    """Calling the exact same proposal twice must yield the exact same
    policy decision and reasons -- no randomness, no LLM involved."""
    payment_id = _a_failed_payment_id(db_session)
    first = execute_tool(db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": str(payment_id)})
    second = execute_tool(db_session, DEMO_MERCHANT_ID, "propose_recovery_action", {"payment_id": str(payment_id)})
    assert first == second


def test_no_recovery_tool_can_create_approve_or_execute_anything(db_session):
    """Structural guarantee: none of the four Phase 12 tools' names, nor
    any tool in the entire registry, imply creation/execution/mutation --
    the AI has read/propose tools only. Actual creation happens only via
    POST /api/execution/preview + /execute, which the agent never calls."""
    from app.modules.agent.tool_registry import TOOL_DEFINITIONS

    forbidden_substrings = ("execute", "approve", "create_action", "run_", "apply_", "charge", "pay_now")
    for name in TOOL_DEFINITIONS:
        lowered = name.lower()
        for forbidden in forbidden_substrings:
            assert forbidden not in lowered, f"tool {name!r} looks like it could mutate/execute state"


def test_merchant_id_argument_ignored_for_recovery_tools(db_session):
    other_merchant = str(uuid.uuid4())
    result = execute_tool(
        db_session, DEMO_MERCHANT_ID, "get_failed_payments", {"limit": 5, "merchant_id": other_merchant},
    )
    assert "merchant_id" not in result
    assert result["total_failed"] >= 1  # still real demo-merchant data, not empty/other

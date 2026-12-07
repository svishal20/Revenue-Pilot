"""
Phase 7 policy engine tests -- ALL against real HTTP requests handled by
the real FastAPI app, backed by a real PostgreSQL test database (never
calling engine.evaluate() directly). See tests/api/conftest.py for the
api_client / merchant_b / raw_session / demo_policy fixtures.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import delete, insert, select

from app.core.constants import DEMO_MERCHANT_ID
from app.models.action import Action
from app.models.customer import Customer
from app.models.enums import ActionExecutionStatus, CustomerSegment, ExecutionMode, PolicyActionType, PolicyDecision
from app.models.policy import Policy

pytestmark = pytest.mark.db

DEMO_ID = uuid.UUID(DEMO_MERCHANT_ID)


def _base_payload(**overrides):
    payload = {"action_type": "discount_offer", "discount_percent": "5", "estimated_cost": "100"}
    payload.update(overrides)
    return payload


def _new_test_customer(raw_session, segment: CustomerSegment = CustomerSegment.ACTIVE) -> Customer:
    """
    Inserts a FRESH, uniquely-identified customer for this test only.
    Cooldown/outreach tests must never reuse a customer another test in
    the same session might also be inserting Action history for --
    each test needs its own clean slate to isolate exactly one
    guardrail at a time.
    """
    now = datetime.now(timezone.utc)
    customer_id = uuid.uuid4()
    raw_session.execute(
        insert(Customer.__table__),
        [{
            "id": customer_id, "merchant_id": DEMO_ID, "name": "Policy Test Customer",
            "email": f"policy-test-{customer_id}@example.com", "phone": None,
            "first_order_at": None, "last_order_at": None, "lifetime_value": Decimal("0.00"),
            "segment": segment, "created_at": now, "updated_at": now,
        }],
    )
    raw_session.commit()
    return raw_session.get(Customer, customer_id)


# --------------------------------------------------------------------
# ALLOW / REQUIRES_REVIEW / DENY -- the three possible decisions
# --------------------------------------------------------------------

def test_simulate_requires_review_by_default(api_client):
    """The seeded demo policy has approval_required=True, so a fully
    compliant action is REQUIRES_REVIEW, never a bare ALLOW."""
    response = api_client.post("/api/policies/simulate", json=_base_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "requires_review"
    assert any("approval" in r.lower() for r in body["reasons"])


def test_simulate_allow_when_approval_not_required(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    response = api_client.post("/api/policies/simulate", json=_base_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "allow"
    assert body["reasons"] == ["Action satisfies all policy guardrails."]


def test_simulate_deny_blocked_action_type(api_client):
    """The seed script blocks win_back_outreach for the demo merchant -- see build_policy()."""
    response = api_client.post("/api/policies/simulate", json=_base_payload(action_type="win_back_outreach"))
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "deny"
    assert any("blocked" in r.lower() for r in body["reasons"])


# --------------------------------------------------------------------
# Maximum discount %
# --------------------------------------------------------------------

def test_simulate_deny_max_discount_percent_exceeded(api_client):
    response = api_client.post("/api/policies/simulate", json=_base_payload(discount_percent="10.01"))
    body = response.json()
    assert body["decision"] == "deny"
    assert any("10.01" in r and "exceeds" in r for r in body["reasons"])


def test_simulate_boundary_max_discount_percent_exactly_at_limit_not_denied(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()
    response = api_client.post("/api/policies/simulate", json=_base_payload(discount_percent="10"))
    body = response.json()
    assert body["decision"] == "allow"


# --------------------------------------------------------------------
# Maximum discount amount
# --------------------------------------------------------------------

def test_simulate_deny_max_discount_amount_exceeded(api_client):
    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(discount_percent="0", discount_amount="2000.01")
    )
    body = response.json()
    assert body["decision"] == "deny"
    assert any("discount amount" in r.lower() for r in body["reasons"])


def test_simulate_boundary_max_discount_amount_exactly_at_limit_not_denied(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()
    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(discount_percent="0", discount_amount="2000")
    )
    assert response.json()["decision"] == "allow"


# --------------------------------------------------------------------
# Minimum margin %
# --------------------------------------------------------------------

def test_simulate_deny_minimum_margin_violated(api_client):
    response = api_client.post("/api/policies/simulate", json=_base_payload(margin_percent="14.99"))
    body = response.json()
    assert body["decision"] == "deny"
    assert any("margin" in r.lower() for r in body["reasons"])


def test_simulate_boundary_margin_exactly_at_minimum_not_denied(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()
    response = api_client.post("/api/policies/simulate", json=_base_payload(margin_percent="15"))
    assert response.json()["decision"] == "allow"


def test_simulate_no_margin_supplied_never_triggers_margin_rule(demo_policy, api_client):
    """No fabricated margin -- when the caller omits margin_percent, the rule is skipped, not denied."""
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()
    response = api_client.post("/api/policies/simulate", json=_base_payload())
    assert response.json()["decision"] == "allow"


# --------------------------------------------------------------------
# Maximum transaction amount, daily budget, monthly budget
# --------------------------------------------------------------------

def test_simulate_deny_max_transaction_amount_exceeded(api_client):
    response = api_client.post("/api/policies/simulate", json=_base_payload(estimated_cost="50000.01"))
    body = response.json()
    assert body["decision"] == "deny"
    assert any("per-transaction" in r for r in body["reasons"])


def test_simulate_deny_daily_budget_exceeded_by_single_action(api_client):
    response = api_client.post("/api/policies/simulate", json=_base_payload(estimated_cost="5000.01"))
    body = response.json()
    assert body["decision"] == "deny"
    assert any("daily budget" in r for r in body["reasons"])


def test_simulate_deny_monthly_budget_combines_with_daily_via_real_history(api_client, raw_session):
    """
    Inserts a real EXECUTED action worth 4000 today, then simulates a
    NEW 1500 action. Neither number alone violates the 5000 daily
    budget, but the combined real spend (5500) does -- this proves the
    batched context loader's aggregate, not just the request body, is
    what's being checked.
    """
    raw_session.execute(
        insert(Action.__table__),
        [{
            "id": uuid.uuid4(), "merchant_id": DEMO_ID, "customer_id": None, "product_id": None,
            "opportunity_id": None, "policy_id": None, "action_type": PolicyActionType.DISCOUNT_OFFER,
            "mode": ExecutionMode.SIMULATE, "status": ActionExecutionStatus.EXECUTED,
            "discount_percent": Decimal("0"), "discount_amount": Decimal("0"),
            "estimated_cost": Decimal("4000.00"), "margin_percent": None, "decision": PolicyDecision.ALLOW,
            "decision_reasons": [], "policy_snapshot": {}, "idempotency_key": None, "approved_by": None,
            "approved_at": None, "executed_at": datetime.now(timezone.utc), "failure_reason": None,
            "created_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc),
        }],
    )
    raw_session.commit()

    response = api_client.post("/api/policies/simulate", json=_base_payload(estimated_cost="1500"))
    body = response.json()
    assert body["decision"] == "deny"
    assert any("daily budget" in r for r in body["reasons"])
    # 5500 is comfortably under the 50000 monthly budget on its own -- confirms this is a
    # DAILY violation specifically, not monthly leaking into the same message.
    assert not any("monthly budget" in r for r in body["reasons"])


# --------------------------------------------------------------------
# Customer segment restrictions
# --------------------------------------------------------------------

def test_simulate_customer_segment_not_allowed(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    policy.allowed_segments = ["vip"]
    session.commit()

    response = api_client.post("/api/policies/simulate", json=_base_payload(customer_segment="active"))
    body = response.json()
    assert body["decision"] == "deny"
    assert any("segment" in r.lower() for r in body["reasons"])


def test_simulate_customer_segment_allowed(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    policy.allowed_segments = ["vip", "active"]
    session.commit()

    response = api_client.post("/api/policies/simulate", json=_base_payload(customer_segment="active"))
    assert response.json()["decision"] == "allow"


def test_simulate_empty_allowed_segments_means_no_restriction(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    policy.allowed_segments = []
    session.commit()

    response = api_client.post("/api/policies/simulate", json=_base_payload(customer_segment="churned"))
    assert response.json()["decision"] == "allow"


def test_simulate_real_customer_segment_overrides_supplied_segment(demo_policy, api_client, raw_session):
    """customer_id, when provided, must resolve segment from the REAL customer row -- never trust a
    client-supplied customer_segment when a real customer is available."""
    from app.models.customer import Customer

    policy, session = demo_policy
    policy.approval_required = False
    policy.allowed_segments = ["vip"]
    session.commit()

    real_customer = raw_session.execute(
        select(Customer).where(Customer.merchant_id == DEMO_ID, Customer.segment != "VIP")
    ).scalars().first()
    assert real_customer is not None

    response = api_client.post(
        "/api/policies/simulate",
        json=_base_payload(customer_id=str(real_customer.id), customer_segment="vip"),
    )
    body = response.json()
    # Even though the request lied and claimed "vip", the real customer's actual segment is used.
    assert body["decision"] == "deny"
    assert any("segment" in r.lower() for r in body["reasons"])


# --------------------------------------------------------------------
# Cooldown
# --------------------------------------------------------------------

def test_simulate_cooldown_blocks_recently_targeted_customer(api_client, raw_session):
    customer = _new_test_customer(raw_session)
    now = datetime.now(timezone.utc)
    raw_session.execute(
        insert(Action.__table__),
        [{
            "id": uuid.uuid4(), "merchant_id": DEMO_ID, "customer_id": customer.id, "product_id": None,
            "opportunity_id": None, "policy_id": None, "action_type": PolicyActionType.DISCOUNT_OFFER,
            "mode": ExecutionMode.SIMULATE, "status": ActionExecutionStatus.EXECUTED,
            "discount_percent": Decimal("0"), "discount_amount": Decimal("0"),
            "estimated_cost": Decimal("10"), "margin_percent": None, "decision": PolicyDecision.ALLOW,
            "decision_reasons": [], "policy_snapshot": {}, "idempotency_key": None, "approved_by": None,
            "approved_at": None, "executed_at": now - timedelta(hours=1), "failure_reason": None,
            "created_at": now - timedelta(hours=1), "updated_at": now - timedelta(hours=1),
        }],
    )
    raw_session.commit()

    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(customer_id=str(customer.id))
    )
    body = response.json()
    assert body["decision"] == "deny"
    assert any("cooldown" in r.lower() for r in body["reasons"])


def test_simulate_cooldown_does_not_block_different_action_type(api_client, raw_session):
    """A cooldown on discount_offer must not block upsell_offer for the same customer."""
    policy_row = raw_session.execute(select(Policy).where(Policy.merchant_id == DEMO_ID)).scalar_one()
    original_approval = policy_row.approval_required
    policy_row.approval_required = False
    raw_session.commit()

    customer = _new_test_customer(raw_session)
    now = datetime.now(timezone.utc)
    raw_session.execute(
        insert(Action.__table__),
        [{
            "id": uuid.uuid4(), "merchant_id": DEMO_ID, "customer_id": customer.id, "product_id": None,
            "opportunity_id": None, "policy_id": None, "action_type": PolicyActionType.DISCOUNT_OFFER,
            "mode": ExecutionMode.SIMULATE, "status": ActionExecutionStatus.EXECUTED,
            "discount_percent": Decimal("0"), "discount_amount": Decimal("0"),
            "estimated_cost": Decimal("10"), "margin_percent": None, "decision": PolicyDecision.ALLOW,
            "decision_reasons": [], "policy_snapshot": {}, "idempotency_key": None, "approved_by": None,
            "approved_at": None, "executed_at": now - timedelta(minutes=5), "failure_reason": None,
            "created_at": now - timedelta(minutes=5), "updated_at": now - timedelta(minutes=5),
        }],
    )
    raw_session.commit()
    try:
        response = api_client.post(
            "/api/policies/simulate",
            json=_base_payload(action_type="upsell_offer", customer_id=str(customer.id)),
        )
        body = response.json()
        assert body["decision"] == "allow"
        assert not any("cooldown" in r.lower() for r in body["reasons"])
    finally:
        policy_row.approval_required = original_approval
        raw_session.commit()


# --------------------------------------------------------------------
# Outreach attempt limits
# --------------------------------------------------------------------

def test_simulate_outreach_attempts_limit_reached(api_client, raw_session):
    """    Default policy allows at most 3 attempts. Inserts 3 EXECUTED actions, all well outside the
    48h cooldown window, so the 4th is denied specifically for the outreach limit, not cooldown."""
    customer = _new_test_customer(raw_session)
    now = datetime.now(timezone.utc)
    rows = []
    for i in range(3):
        days_ago = 10 + i * 5  # all well outside the 48h cooldown window
        rows.append({
            "id": uuid.uuid4(), "merchant_id": DEMO_ID, "customer_id": customer.id, "product_id": None,
            "opportunity_id": None, "policy_id": None, "action_type": PolicyActionType.DISCOUNT_OFFER,
            "mode": ExecutionMode.SIMULATE, "status": ActionExecutionStatus.EXECUTED,
            "discount_percent": Decimal("0"), "discount_amount": Decimal("0"),
            "estimated_cost": Decimal("10"), "margin_percent": None, "decision": PolicyDecision.ALLOW,
            "decision_reasons": [], "policy_snapshot": {}, "idempotency_key": None, "approved_by": None,
            "approved_at": None, "executed_at": now - timedelta(days=days_ago),
            "failure_reason": None, "created_at": now - timedelta(days=days_ago),
            "updated_at": now - timedelta(days=days_ago),
        })
    raw_session.execute(insert(Action.__table__), rows)
    raw_session.commit()

    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(customer_id=str(customer.id))
    )
    body = response.json()
    assert body["decision"] == "deny"
    assert any("outreach" in r.lower() for r in body["reasons"])
    assert not any("cooldown" in r.lower() for r in body["reasons"])


# --------------------------------------------------------------------
# Zero values / boundaries
# --------------------------------------------------------------------

def test_simulate_all_zero_values_never_trip_numeric_guardrails(demo_policy, api_client):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()
    response = api_client.post(
        "/api/policies/simulate",
        json=_base_payload(discount_percent="0", discount_amount="0", estimated_cost="0"),
    )
    assert response.json()["decision"] == "allow"


def test_simulate_zero_max_outreach_attempts_denies_any_attempt(demo_policy, api_client, raw_session):
    policy, session = demo_policy
    policy.max_outreach_attempts = 0
    session.commit()
    customer = _new_test_customer(raw_session)

    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(customer_id=str(customer.id))
    )
    body = response.json()
    assert body["decision"] == "deny"
    assert any("outreach" in r.lower() for r in body["reasons"])


# --------------------------------------------------------------------
# Repeated deterministic evaluation
# --------------------------------------------------------------------

def test_simulate_is_deterministic_across_repeated_calls(api_client):
    payload = _base_payload(discount_percent="7", margin_percent="20", estimated_cost="300")
    first = api_client.post("/api/policies/simulate", json=payload).json()
    second = api_client.post("/api/policies/simulate", json=payload).json()
    third = api_client.post("/api/policies/simulate", json=payload).json()
    assert first["decision"] == second["decision"] == third["decision"]
    assert first["reasons"] == second["reasons"] == third["reasons"]
    assert first["policy_snapshot"] == second["policy_snapshot"] == third["policy_snapshot"]


def test_simulate_never_persists_an_action_row(api_client, raw_session):
    """/api/policies/simulate is a pure what-if -- it must never create an Action row."""
    before = raw_session.execute(select(Action).where(Action.merchant_id == DEMO_ID)).scalars().all()
    api_client.post("/api/policies/simulate", json=_base_payload())
    raw_session.commit()
    after = raw_session.execute(select(Action).where(Action.merchant_id == DEMO_ID)).scalars().all()
    assert len(before) == len(after)


# --------------------------------------------------------------------
# Invalid payloads / missing or invalid policy
# --------------------------------------------------------------------

def test_simulate_missing_action_type_is_422(api_client):
    response = api_client.post("/api/policies/simulate", json={})
    assert response.status_code == 422


def test_simulate_invalid_action_type_enum_is_422(api_client):
    response = api_client.post("/api/policies/simulate", json=_base_payload(action_type="not_a_real_type"))
    assert response.status_code == 422


def test_simulate_negative_discount_percent_is_422(api_client):
    response = api_client.post("/api/policies/simulate", json=_base_payload(discount_percent="-5"))
    assert response.status_code == 422


def test_simulate_discount_percent_over_100_is_422(api_client):
    response = api_client.post("/api/policies/simulate", json=_base_payload(discount_percent="150"))
    assert response.status_code == 422


def test_simulate_nonexistent_customer_id_is_400(api_client):
    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(customer_id=str(uuid.uuid4()))
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_POLICY_REQUEST"


def test_simulate_nonexistent_product_id_is_400(api_client):
    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(product_id=str(uuid.uuid4()))
    )
    assert response.status_code == 400


def test_simulate_returns_404_when_merchant_has_no_policy(raw_session, api_client):
    """Deletes and reinserts the demo policy row around the request to genuinely exercise the
    'no policy configured' path, rather than mocking it."""
    policy = raw_session.execute(select(Policy).where(Policy.merchant_id == DEMO_ID)).scalar_one()
    snapshot = {c.name: getattr(policy, c.name) for c in Policy.__table__.columns}
    raw_session.execute(delete(Policy).where(Policy.merchant_id == DEMO_ID))
    raw_session.commit()
    try:
        response = api_client.post("/api/policies/simulate", json=_base_payload())
        assert response.status_code == 404
        get_response = api_client.get("/api/policies")
        assert get_response.status_code == 404
    finally:
        raw_session.execute(insert(Policy.__table__), [snapshot])
        raw_session.commit()


# --------------------------------------------------------------------
# Merchant isolation
# --------------------------------------------------------------------

def test_simulate_rejects_other_merchants_customer_id(api_client, merchant_b):
    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(customer_id=str(merchant_b["customer_id"]))
    )
    assert response.status_code == 400


def test_simulate_rejects_other_merchants_product_id(api_client, merchant_b):
    response = api_client.post(
        "/api/policies/simulate", json=_base_payload(product_id=str(merchant_b["product_id"]))
    )
    assert response.status_code == 400


def test_simulate_evaluates_against_the_correct_merchants_policy(api_client, merchant_b):
    """Merchant B's real policy caps max_discount_percent at 15 (see conftest.merchant_b) -- a
    demo-merchant (max 10) simulate call must never be evaluated against Merchant B's numbers."""
    response = api_client.post("/api/policies/simulate", json=_base_payload(discount_percent="12"))
    body = response.json()
    assert body["decision"] == "deny"
    assert body["policy_snapshot"]["max_discount_percent"] == "10.00"

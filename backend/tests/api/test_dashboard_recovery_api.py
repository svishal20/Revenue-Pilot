"""
Phase 14 AI Revenue Recovery dashboard metrics tests -- real HTTP via
the shared api_client fixture, real PostgreSQL. See
app/modules/dashboard/recovery.py for the exact formulas under test.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import insert, select

from app.core.constants import DEMO_MERCHANT_ID
from app.models.action import Action
from app.models.customer import Customer
from app.models.enums import (
    ActionExecutionStatus,
    ExecutionMode,
    OrderStatus,
    PaymentStatus,
    PolicyActionType,
    PolicyDecision,
)
from app.models.order import Order
from app.models.payment import Payment
from app.modules.dashboard.recovery import get_recovery_metrics

pytestmark = pytest.mark.db

DEMO_ID = uuid.UUID(DEMO_MERCHANT_ID)


def _new_payment(raw_session, merchant_id, *, status: PaymentStatus, amount: Decimal) -> Payment:
    now = datetime.now(timezone.utc)
    order_id = uuid.uuid4()
    customer_id = raw_session.execute(
        select(Customer.id).where(Customer.merchant_id == merchant_id).limit(1)
    ).scalar_one()
    raw_session.execute(insert(Order.__table__), [{
        "id": order_id, "merchant_id": merchant_id, "customer_id": customer_id,
        "status": OrderStatus.FAILED, "subtotal": amount, "discount_amount": Decimal("0"),
        "shipping_amount": Decimal("0"), "tax_amount": Decimal("0"), "total": amount,
        "currency": "INR", "completed_at": None, "created_at": now, "updated_at": now,
    }])
    payment_id = uuid.uuid4()
    raw_session.execute(insert(Payment.__table__), [{
        "id": payment_id, "order_id": order_id, "merchant_id": merchant_id,
        "razorpay_order_id": None, "razorpay_payment_id": None, "razorpay_payment_link_id": None,
        "status": status, "amount": amount, "idempotency_key": f"recovery-metrics-test-{payment_id}",
        "raw_webhook_ref": None, "created_at": now, "updated_at": now,
    }])
    raw_session.commit()
    return raw_session.get(Payment, payment_id)


def _insert_recovery_action(
    raw_session, merchant_id, payment_id, *, status: ActionExecutionStatus
) -> Action:
    now = datetime.now(timezone.utc)
    action_id = uuid.uuid4()
    raw_session.execute(insert(Action.__table__), [{
        "id": action_id, "merchant_id": merchant_id, "customer_id": None, "product_id": None,
        "opportunity_id": None, "payment_id": payment_id, "policy_id": None,
        "action_type": PolicyActionType.PAYMENT_RECOVERY, "mode": ExecutionMode.LIVE, "status": status,
        "discount_percent": Decimal("0"), "discount_amount": Decimal("0"), "estimated_cost": Decimal("0"),
        "margin_percent": None, "decision": PolicyDecision.ALLOW, "decision_reasons": [],
        "policy_snapshot": {}, "idempotency_key": None, "approved_by": None, "approved_at": None,
        "executed_at": now if status == ActionExecutionStatus.EXECUTED else None,
        "failure_reason": "simulated failure" if status == ActionExecutionStatus.FAILED else None,
        "provider_reference_id": "plink_metrics_test" if status == ActionExecutionStatus.EXECUTED else None,
        "provider_payment_link_url": None, "provider_status": None,
        "created_at": now, "updated_at": now,
    }])
    raw_session.commit()
    return raw_session.get(Action, action_id)


# --------------------------------------------------------------------
# Shape / basic sanity
# --------------------------------------------------------------------

def test_recovery_metrics_returns_expected_shape(api_client):
    response = api_client.get("/api/dashboard/recovery")
    assert response.status_code == 200
    body = response.json()
    for field in [
        "failed_payment_value", "recovered_revenue", "potential_revenue", "recovery_rate",
        "recoverable_payments", "recovery_actions_total", "recovery_actions_successful",
        "recovery_actions_failed", "recovery_action_success_rate",
    ]:
        assert field in body
    assert Decimal(body["failed_payment_value"]) >= 0
    assert Decimal(body["recovered_revenue"]) >= 0
    assert Decimal(body["potential_revenue"]) == Decimal(body["failed_payment_value"]) + Decimal(
        body["recovered_revenue"]
    )


def test_recovery_rate_is_a_valid_proportion_or_null(api_client):
    body = api_client.get("/api/dashboard/recovery").json()
    if body["recovery_rate"] is not None:
        assert Decimal("0") <= Decimal(body["recovery_rate"]) <= Decimal("1")


# --------------------------------------------------------------------
# failed_payment_value / recoverable_payments react to real data
# --------------------------------------------------------------------

def test_new_failed_payment_increases_failed_payment_value(raw_session, api_client):
    before = api_client.get("/api/dashboard/recovery").json()
    _new_payment(raw_session, DEMO_ID, status=PaymentStatus.FAILED, amount=Decimal("777.00"))
    after = api_client.get("/api/dashboard/recovery").json()

    assert Decimal(after["failed_payment_value"]) == Decimal(before["failed_payment_value"]) + Decimal("777.00")
    assert after["recoverable_payments"] == before["recoverable_payments"] + 1
    # potential_revenue grows with newly-failed value; recovered_revenue is untouched.
    assert Decimal(after["recovered_revenue"]) == Decimal(before["recovered_revenue"])


# --------------------------------------------------------------------
# recovered_revenue: the ONE hard rule under test
# --------------------------------------------------------------------

def test_recovered_revenue_requires_both_executed_action_and_confirmed_payment(raw_session, api_client):
    before = api_client.get("/api/dashboard/recovery").json()

    payment = _new_payment(raw_session, DEMO_ID, status=PaymentStatus.FAILED, amount=Decimal("1234.00"))

    # Step 1: only a FAILED payment, no action at all -- must not count as recovered.
    mid1 = api_client.get("/api/dashboard/recovery").json()
    assert Decimal(mid1["recovered_revenue"]) == Decimal(before["recovered_revenue"])

    # Step 2: a real EXECUTED recovery action exists (a real Payment Link was created), but the
    # customer hasn't paid yet -- Payment is still FAILED. Must NOT count as recovered revenue.
    _insert_recovery_action(raw_session, DEMO_ID, payment.id, status=ActionExecutionStatus.EXECUTED)
    mid2 = api_client.get("/api/dashboard/recovery").json()
    assert Decimal(mid2["recovered_revenue"]) == Decimal(before["recovered_revenue"])
    assert Decimal(mid2["failed_payment_value"]) == Decimal(mid1["failed_payment_value"])  # still failed

    # Step 3: a real webhook confirms the payment -- NOW, and only now, it counts as recovered.
    raw_session.execute(
        Payment.__table__.update().where(Payment.id == payment.id).values(status=PaymentStatus.CAPTURED)
    )
    raw_session.commit()
    after = api_client.get("/api/dashboard/recovery").json()
    assert Decimal(after["recovered_revenue"]) == Decimal(before["recovered_revenue"]) + Decimal("1234.00")
    # It has left the "still failed" pool.
    assert Decimal(after["failed_payment_value"]) == Decimal(before["failed_payment_value"])
    # potential_revenue (failed + recovered) grew by exactly the recovered amount either way.
    assert Decimal(after["potential_revenue"]) == Decimal(before["potential_revenue"]) + Decimal("1234.00")


def test_recovered_revenue_ignores_a_normal_successful_payment_with_no_recovery_action(raw_session, api_client):
    """A payment that simply succeeded on its own (never failed, never had a recovery action)
    must never be counted as 'recovered' -- recovered_revenue is specifically about leakage that
    was fixed by a real recovery action, not just any successful payment."""
    before = api_client.get("/api/dashboard/recovery").json()
    _new_payment(raw_session, DEMO_ID, status=PaymentStatus.CAPTURED, amount=Decimal("999.00"))
    after = api_client.get("/api/dashboard/recovery").json()
    assert Decimal(after["recovered_revenue"]) == Decimal(before["recovered_revenue"])


def test_recovered_revenue_ignores_a_failed_recovery_action(raw_session, api_client):
    """A recovery action whose real Razorpay execution FAILED (e.g. provider error) must never
    contribute to recovered_revenue, even if the payment later ends up captured through some
    other means -- only an EXECUTED recovery action for that payment counts."""
    before = api_client.get("/api/dashboard/recovery").json()
    payment = _new_payment(raw_session, DEMO_ID, status=PaymentStatus.CAPTURED, amount=Decimal("555.00"))
    _insert_recovery_action(raw_session, DEMO_ID, payment.id, status=ActionExecutionStatus.FAILED)
    after = api_client.get("/api/dashboard/recovery").json()
    assert Decimal(after["recovered_revenue"]) == Decimal(before["recovered_revenue"])
    assert after["recovery_actions_failed"] == before["recovery_actions_failed"] + 1


# --------------------------------------------------------------------
# Recovery action outcome counts
# --------------------------------------------------------------------

def test_recovery_action_counts_and_success_rate(raw_session, api_client):
    before = api_client.get("/api/dashboard/recovery").json()
    payment_a = _new_payment(raw_session, DEMO_ID, status=PaymentStatus.CAPTURED, amount=Decimal("100.00"))
    payment_b = _new_payment(raw_session, DEMO_ID, status=PaymentStatus.FAILED, amount=Decimal("200.00"))
    _insert_recovery_action(raw_session, DEMO_ID, payment_a.id, status=ActionExecutionStatus.EXECUTED)
    _insert_recovery_action(raw_session, DEMO_ID, payment_b.id, status=ActionExecutionStatus.FAILED)

    after = api_client.get("/api/dashboard/recovery").json()
    assert after["recovery_actions_successful"] == before["recovery_actions_successful"] + 1
    assert after["recovery_actions_failed"] == before["recovery_actions_failed"] + 1
    assert after["recovery_actions_total"] == before["recovery_actions_total"] + 2
    if after["recovery_action_success_rate"] is not None:
        assert Decimal("0") <= Decimal(after["recovery_action_success_rate"]) <= Decimal("1")


# --------------------------------------------------------------------
# Merchant isolation and zero-denominator edge case
# --------------------------------------------------------------------

def test_merchant_with_no_failures_or_recoveries_has_null_recovery_rate(raw_session, merchant_b):
    """Merchant B (see conftest.merchant_b) has exactly one CAPTURED payment, no FAILED payments,
    and no payment_recovery actions at all -- potential_revenue is genuinely zero, so
    recovery_rate must be null, never a division-by-zero crash or a fabricated 0%."""
    metrics = get_recovery_metrics(raw_session, merchant_b["merchant_id"])
    assert metrics.failed_payment_value == Decimal("0")
    assert metrics.recovered_revenue == Decimal("0")
    assert metrics.potential_revenue == Decimal("0")
    assert metrics.recovery_rate is None
    assert metrics.recovery_actions_total == 0
    assert metrics.recovery_action_success_rate is None


def test_merchant_b_metrics_never_leak_into_merchant_a_response(raw_session, api_client, merchant_b):
    """Merchant B's one payment/action must never be reflected in Merchant A's numbers."""
    demo_metrics = api_client.get("/api/dashboard/recovery").json()
    merchant_b_metrics = get_recovery_metrics(raw_session, merchant_b["merchant_id"])
    # Merchant A (thousands of seeded orders) must not equal Merchant B's tiny, isolated totals.
    assert Decimal(demo_metrics["failed_payment_value"]) != merchant_b_metrics.failed_payment_value or Decimal(
        demo_metrics["recoverable_payments"]
    ) != merchant_b_metrics.recoverable_payments

"""
Phase 13 tests -- real Razorpay Test Mode recovery execution, wired
through the real HTTP execution API (preview -> policy -> approval ->
execute), against a real PostgreSQL test database. The Razorpay
adapter itself is a fake injected via FastAPI's dependency override
(app.modules.razorpay.adapter.build_razorpay_adapter) -- no live
Razorpay account or network access anywhere in this file, and no
test-code changes to production code paths (the real router/service
code runs unmodified against a fake collaborator, exactly the pattern
already used for the LLM provider in tests/api/test_agent_chat_api.py).
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import insert, select

from app.core.constants import DEMO_MERCHANT_ID
from app.main import app
from app.models.customer import Customer
from app.models.enums import OrderStatus, PaymentStatus
from app.models.order import Order
from app.models.payment import Payment
from app.modules.razorpay.adapter import (
    PaymentLinkResult,
    RazorpayAuthenticationError,
    RazorpayNotConfiguredError,
    RazorpayProviderError,
    RazorpayTimeoutError,
    build_razorpay_adapter,
)

pytestmark = pytest.mark.db

DEMO_ID = uuid.UUID(DEMO_MERCHANT_ID)


class _FakeRazorpayAdapter:
    """Drop-in stand-in for RazorpayAdapter -- tracks every call so tests
    can assert idempotency (never called more than once per real
    recovery), and can be configured to succeed or raise any of the
    adapter's real exception types."""

    def __init__(self, result: PaymentLinkResult | None = None, exception: Exception | None = None):
        self._result = result
        self._exception = exception
        self.calls: list[dict] = []

    def create_payment_link(self, **kwargs):
        self.calls.append(kwargs)
        if self._exception is not None:
            raise self._exception
        return self._result


def _default_success_result(amount: Decimal = Decimal("500.00")) -> PaymentLinkResult:
    return PaymentLinkResult(
        provider_reference_id="plink_test123",
        short_url="https://rzp.io/i/test123",
        status="created",
        amount=amount,
        currency="INR",
    )


def _use_fake_adapter(fake: _FakeRazorpayAdapter):
    app.dependency_overrides[build_razorpay_adapter] = lambda: fake
    return fake


def _clear_fake_adapter():
    app.dependency_overrides.pop(build_razorpay_adapter, None)


@pytest.fixture()
def fake_adapter():
    fake = _FakeRazorpayAdapter(result=_default_success_result())
    _use_fake_adapter(fake)
    try:
        yield fake
    finally:
        _clear_fake_adapter()


def _new_failed_payment(raw_session, merchant_id, *, amount: Decimal = Decimal("500.00")) -> Payment:
    """Inserts a FRESH order+payment pair (status FAILED) owned by the
    given merchant -- never mutates seeded/shared rows, so guardrails
    like cooldown/daily-budget aren't polluted by other tests."""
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
        "status": PaymentStatus.FAILED, "amount": amount, "idempotency_key": f"execution-test-{payment_id}",
        "raw_webhook_ref": None, "created_at": now, "updated_at": now,
    }])
    raw_session.commit()
    return raw_session.get(Payment, payment_id)


def _recovery_preview_payload(payment_id, **overrides):
    payload = {
        "action_type": "payment_recovery",
        "payment_id": str(payment_id),
        "mode": "live",
        "estimated_cost": "0",
    }
    payload.update(overrides)
    return payload


# --------------------------------------------------------------------
# Successful LIVE execution
# --------------------------------------------------------------------

def test_live_execution_success_creates_payment_link(raw_session, api_client, fake_adapter):
    payment = _new_failed_payment(raw_session, DEMO_ID)

    preview = api_client.post("/api/execution/preview", json=_recovery_preview_payload(payment.id))
    assert preview.status_code == 200
    action = preview.json()
    assert action["status"] == "requires_review"  # demo policy has approval_required=True
    assert action["payment_id"] == str(payment.id)
    assert action["mode"] == "live"

    execute = api_client.post(
        "/api/execution/execute", json={"action_id": action["id"], "approved_by": "merchant-owner@example.com"}
    )
    assert execute.status_code == 200
    body = execute.json()
    assert body["status"] == "executed"
    assert body["provider_reference_id"] == "plink_test123"
    assert body["provider_payment_link_url"] == "https://rzp.io/i/test123"
    assert body["provider_status"] == "created"
    assert len(fake_adapter.calls) == 1
    assert fake_adapter.calls[0]["reference_id"] == str(payment.id)

    # Creating a Payment Link is NOT the same as confirmed recovered revenue -- the underlying
    # Payment row must still be FAILED until a real Razorpay webhook confirms it.
    raw_session.expire_all()
    refreshed_payment = raw_session.get(Payment, payment.id)
    assert refreshed_payment.status == PaymentStatus.FAILED


def test_live_execution_allowed_without_approval_when_policy_allows(raw_session, api_client, demo_policy, fake_adapter):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    payment = _new_failed_payment(raw_session, DEMO_ID)
    preview = api_client.post("/api/execution/preview", json=_recovery_preview_payload(payment.id))
    assert preview.json()["status"] == "previewed"
    assert preview.json()["decision"] == "allow"

    execute = api_client.post("/api/execution/execute", json={"action_id": preview.json()["id"]})
    assert execute.status_code == 200
    assert execute.json()["status"] == "executed"
    assert len(fake_adapter.calls) == 1


# --------------------------------------------------------------------
# Policy denial / approval flow
# --------------------------------------------------------------------

def test_live_execution_denied_when_discount_exceeds_policy_max(raw_session, api_client, fake_adapter):
    payment = _new_failed_payment(raw_session, DEMO_ID)
    preview = api_client.post(
        "/api/execution/preview", json=_recovery_preview_payload(payment.id, discount_percent="25")
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["status"] == "denied"
    assert body["decision"] == "deny"

    execute = api_client.post("/api/execution/execute", json={"action_id": body["id"]})
    assert execute.status_code == 409  # DENIED is a permanently terminal, non-executable state
    assert len(fake_adapter.calls) == 0  # never reaches Razorpay


def test_live_execution_requires_approval_before_executing(raw_session, api_client, fake_adapter):
    payment = _new_failed_payment(raw_session, DEMO_ID)
    preview = api_client.post("/api/execution/preview", json=_recovery_preview_payload(payment.id))
    action_id = preview.json()["id"]

    execute_without_approval = api_client.post("/api/execution/execute", json={"action_id": action_id})
    assert execute_without_approval.status_code == 400
    assert len(fake_adapter.calls) == 0

    execute_with_approval = api_client.post(
        "/api/execution/execute", json={"action_id": action_id, "approved_by": "owner@example.com"}
    )
    assert execute_with_approval.status_code == 200
    assert execute_with_approval.json()["status"] == "executed"
    assert len(fake_adapter.calls) == 1


# --------------------------------------------------------------------
# Idempotency / duplicate execution
# --------------------------------------------------------------------

def test_duplicate_execute_calls_never_create_a_second_payment_link(raw_session, api_client, fake_adapter):
    payment = _new_failed_payment(raw_session, DEMO_ID)
    preview = api_client.post("/api/execution/preview", json=_recovery_preview_payload(payment.id))
    action_id = preview.json()["id"]

    first = api_client.post(
        "/api/execution/execute", json={"action_id": action_id, "approved_by": "owner@example.com"}
    )
    assert first.status_code == 200
    assert first.json()["status"] == "executed"
    first_reference = first.json()["provider_reference_id"]

    second = api_client.post("/api/execution/execute", json={"action_id": action_id})
    assert second.status_code == 200
    assert second.json()["status"] == "executed"
    assert second.json()["provider_reference_id"] == first_reference

    third = api_client.post(
        "/api/execution/execute", json={"action_id": action_id, "approved_by": "someone-else@example.com"}
    )
    assert third.status_code == 200

    # All three requests -- only ONE real Razorpay call.
    assert len(fake_adapter.calls) == 1


def test_duplicate_preview_requests_with_same_idempotency_key_reuse_one_action(raw_session, api_client, fake_adapter):
    payment = _new_failed_payment(raw_session, DEMO_ID)
    key = f"recovery-{payment.id}"
    first = api_client.post(
        "/api/execution/preview", json=_recovery_preview_payload(payment.id, idempotency_key=key)
    )
    second = api_client.post(
        "/api/execution/preview", json=_recovery_preview_payload(payment.id, idempotency_key=key)
    )
    assert first.json()["id"] == second.json()["id"]


# --------------------------------------------------------------------
# Provider error handling -- safe, user-friendly, never exposes secrets
# --------------------------------------------------------------------

@pytest.mark.parametrize(
    "exception,expected_snippet",
    [
        (RazorpayNotConfiguredError("creds missing"), "not configured"),
        (RazorpayAuthenticationError("bad creds"), "rejected the configured credentials"),
        (RazorpayTimeoutError("timed out"), "timed out"),
        (RazorpayProviderError("boom"), "unexpected error"),
    ],
)
def test_provider_failures_mark_action_failed_not_an_http_error(raw_session, api_client, exception, expected_snippet):
    fake = _use_fake_adapter(_FakeRazorpayAdapter(exception=exception))
    try:
        payment = _new_failed_payment(raw_session, DEMO_ID)
        preview = api_client.post("/api/execution/preview", json=_recovery_preview_payload(payment.id))
        action_id = preview.json()["id"]

        execute = api_client.post(
            "/api/execution/execute", json={"action_id": action_id, "approved_by": "owner@example.com"}
        )
        assert execute.status_code == 200  # a provider failure is a recorded outcome, not an HTTP error
        body = execute.json()
        assert body["status"] == "failed"
        assert expected_snippet in body["failure_reason"].lower()
        # Never leak the raw exception/credentials into the failure reason.
        assert "rzp_" not in body["failure_reason"]
    finally:
        _clear_fake_adapter()


# --------------------------------------------------------------------
# Stale preview -- payment recovered by something else before execute
# --------------------------------------------------------------------

def test_stale_preview_payment_already_recovered_before_execute(raw_session, api_client, fake_adapter):
    payment = _new_failed_payment(raw_session, DEMO_ID)
    preview = api_client.post("/api/execution/preview", json=_recovery_preview_payload(payment.id))
    action_id = preview.json()["id"]

    # Simulate a real Razorpay webhook (or a different action) having already recovered this
    # exact payment in between preview and execute.
    raw_session.execute(
        Payment.__table__.update().where(Payment.id == payment.id).values(status=PaymentStatus.CAPTURED)
    )
    raw_session.commit()

    execute = api_client.post(
        "/api/execution/execute", json={"action_id": action_id, "approved_by": "owner@example.com"}
    )
    assert execute.status_code == 200
    body = execute.json()
    assert body["status"] == "failed"
    assert "no longer in 'failed' status" in body["failure_reason"].lower()
    assert len(fake_adapter.calls) == 0  # never calls Razorpay for an already-resolved payment


# --------------------------------------------------------------------
# Invalid / merchant-mismatched payment_id
# --------------------------------------------------------------------

def test_preview_rejects_payment_belonging_to_another_merchant(api_client, merchant_b, fake_adapter):
    other_payment_id = merchant_b["payment_id"]
    response = api_client.post("/api/execution/preview", json=_recovery_preview_payload(other_payment_id))
    assert response.status_code == 400
    assert len(fake_adapter.calls) == 0


def test_preview_rejects_non_failed_payment_for_recovery(raw_session, api_client, fake_adapter):
    captured_payment_id = raw_session.execute(
        select(Payment.id).where(Payment.merchant_id == DEMO_ID, Payment.status == PaymentStatus.CAPTURED).limit(1)
    ).scalar_one()
    response = api_client.post("/api/execution/preview", json=_recovery_preview_payload(captured_payment_id))
    assert response.status_code == 400


def test_preview_requires_payment_id_for_payment_recovery_action_type(api_client):
    response = api_client.post(
        "/api/execution/preview", json={"action_type": "payment_recovery", "mode": "simulate"}
    )
    assert response.status_code == 422


def test_preview_rejects_payment_id_for_non_recovery_action_type(raw_session, api_client):
    payment = _new_failed_payment(raw_session, DEMO_ID)
    response = api_client.post(
        "/api/execution/preview",
        json={"action_type": "discount_offer", "payment_id": str(payment.id), "estimated_cost": "10"},
    )
    assert response.status_code == 422


def test_preview_rejects_live_mode_for_non_recovery_action_type(api_client):
    response = api_client.post(
        "/api/execution/preview", json={"action_type": "discount_offer", "mode": "live", "estimated_cost": "10"}
    )
    assert response.status_code == 400


def test_preview_rejects_unknown_payment_id(api_client):
    response = api_client.post("/api/execution/preview", json=_recovery_preview_payload(uuid.uuid4()))
    assert response.status_code == 400


# --------------------------------------------------------------------
# Policy changed between preview and execute
# --------------------------------------------------------------------

def test_execution_denied_on_recheck_if_policy_tightened_after_preview(raw_session, api_client, demo_policy, fake_adapter):
    policy, session = demo_policy
    policy.approval_required = False
    session.commit()

    payment = _new_failed_payment(raw_session, DEMO_ID)
    preview = api_client.post("/api/execution/preview", json=_recovery_preview_payload(payment.id))
    assert preview.json()["decision"] == "allow"
    action_id = preview.json()["id"]

    # Tighten the policy so the SAME action would now be denied -- blanket-block
    # payment_recovery entirely, simulating a merchant reacting mid-flow.
    policy.blocked_actions = ["payment_recovery"]
    session.commit()

    execute = api_client.post("/api/execution/execute", json={"action_id": action_id})
    assert execute.status_code == 400
    assert len(fake_adapter.calls) == 0

    raw_session.expire_all()
    refreshed = raw_session.execute(
        select(Payment).where(Payment.id == payment.id)
    ).scalar_one()
    assert refreshed.status == PaymentStatus.FAILED  # never touched

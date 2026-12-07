"""
Phase 11 Razorpay webhook tests -- real HTTP requests against the real
FastAPI app (via the shared api_client fixture), real PostgreSQL,
real HMAC-SHA256 signature computation/verification (never mocked at
the adapter boundary for signature checks -- that logic is exactly
what's under test). No live Razorpay account or network access is
required or used anywhere in this file.
"""
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import insert, select

from app.core.config import get_settings
from app.core.constants import DEMO_MERCHANT_ID
from app.main import app
from app.models.enums import OrderStatus, PaymentStatus
from app.models.order import Order
from app.models.payment import Payment
from app.models.payment_event import PaymentEvent

pytestmark = pytest.mark.db

DEMO_ID = uuid.UUID(DEMO_MERCHANT_ID)
WEBHOOK_SECRET = "test-razorpay-webhook-secret-abc123"


@pytest.fixture()
def webhook_secret():
    """Overrides Settings.RAZORPAY_WEBHOOK_SECRET for the app under test,
    the same dependency-override pattern used for the LLM provider in
    tests/api/test_agent_chat_api.py -- never a real credential."""
    original = get_settings()
    patched = original.model_copy(update={"RAZORPAY_WEBHOOK_SECRET": WEBHOOK_SECRET})
    app.dependency_overrides[get_settings] = lambda: patched
    yield WEBHOOK_SECRET
    app.dependency_overrides.pop(get_settings, None)


def _sign(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _post_webhook(api_client, payload: dict, secret: str | None, *, event_id: str | None = None,
                   raw_body: bytes | None = None, bad_signature: bool = False):
    body = raw_body if raw_body is not None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if bad_signature:
        headers["X-Razorpay-Signature"] = "0" * 64
    elif secret is not None:
        headers["X-Razorpay-Signature"] = _sign(body, secret)
    if event_id:
        headers["X-Razorpay-Event-Id"] = event_id
    return api_client.post("/api/webhooks/razorpay", content=body, headers=headers)


def _new_test_payment(raw_session, merchant_id, *, razorpay_order_id: str | None = None,
                       status: PaymentStatus = PaymentStatus.CREATED, amount: Decimal = Decimal("500.00")) -> Payment:
    """Inserts a FRESH order+payment pair for this test only, owned by
    the given merchant -- never mutates seeded/shared rows."""
    now = datetime.now(timezone.utc)
    order_id = uuid.uuid4()
    raw_session.execute(insert(Order.__table__), [{
        "id": order_id, "merchant_id": merchant_id,
        "customer_id": raw_session.execute(
            select(Order.customer_id).where(Order.merchant_id == merchant_id).limit(1)
        ).scalar_one(),
        "status": OrderStatus.FAILED, "subtotal": amount, "discount_amount": Decimal("0"),
        "shipping_amount": Decimal("0"), "tax_amount": Decimal("0"), "total": amount,
        "currency": "INR", "completed_at": None, "created_at": now, "updated_at": now,
    }])
    payment_id = uuid.uuid4()
    raw_session.execute(insert(Payment.__table__), [{
        "id": payment_id, "order_id": order_id, "merchant_id": merchant_id,
        "razorpay_order_id": razorpay_order_id, "razorpay_payment_id": None, "razorpay_payment_link_id": None,
        "status": status, "amount": amount, "idempotency_key": f"webhook-test-{payment_id}",
        "raw_webhook_ref": None, "created_at": now, "updated_at": now,
    }])
    raw_session.commit()
    return raw_session.get(Payment, payment_id)


def _payment_event_payload(event: str, *, order_id: str | None, payment_id: str, amount_paise: int,
                            currency: str = "INR", status: str = "captured", notes: dict | None = None) -> dict:
    return {
        "entity": "event",
        "account_id": "acc_test",
        "event": event,
        "contains": ["payment"],
        "payload": {
            "payment": {
                "entity": {
                    "id": payment_id,
                    "order_id": order_id,
                    "amount": amount_paise,
                    "currency": currency,
                    "status": status,
                    "notes": notes or {},
                }
            }
        },
        "created_at": 1_700_000_000,
    }


def _order_paid_payload(*, order_id: str, amount_paise: int, currency: str = "INR",
                         notes: dict | None = None) -> dict:
    return {
        "entity": "event",
        "account_id": "acc_test",
        "event": "order.paid",
        "contains": ["order", "payment"],
        "payload": {
            "order": {"entity": {"id": order_id, "amount": amount_paise, "currency": currency, "status": "paid",
                                  "notes": notes or {}}},
            "payment": {"entity": {"id": "pay_orderpaid_test", "order_id": order_id, "amount": amount_paise,
                                    "currency": currency, "status": "captured", "notes": notes or {}}},
        },
        "created_at": 1_700_000_001,
    }


def _count_payment_events(raw_session) -> int:
    return len(raw_session.execute(select(PaymentEvent)).scalars().all())


# --------------------------------------------------------------------
# Valid webhook, correct payment mapping, correct amount/currency
# --------------------------------------------------------------------

def test_valid_payment_captured_webhook_updates_matching_payment(api_client, raw_session, webhook_secret):
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    payment = _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id, status=PaymentStatus.CREATED)

    payload = _payment_event_payload(
        "payment.captured", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}",
        amount_paise=52500, status="captured",
    )
    response = _post_webhook(api_client, payload, webhook_secret)

    assert response.status_code == 200
    body = response.json()
    assert body["received"] is True
    assert body["duplicate"] is False
    assert body["payment_updated"] is True

    raw_session.expire_all()
    updated = raw_session.get(Payment, payment.id)
    assert updated.status == PaymentStatus.CAPTURED
    assert updated.razorpay_payment_id is not None
    assert updated.raw_webhook_ref is not None


def test_valid_payment_failed_webhook_marks_payment_failed(api_client, raw_session, webhook_secret):
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    payment = _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id, status=PaymentStatus.CREATED)

    payload = _payment_event_payload(
        "payment.failed", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}",
        amount_paise=52500, status="failed",
    )
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    assert response.json()["payment_updated"] is True

    raw_session.expire_all()
    updated = raw_session.get(Payment, payment.id)
    assert updated.status == PaymentStatus.FAILED


def test_order_paid_webhook_marks_payment_captured(api_client, raw_session, webhook_secret):
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    payment = _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id, status=PaymentStatus.CREATED)

    payload = _order_paid_payload(order_id=razorpay_order_id, amount_paise=52500)
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    assert response.json()["event_type"] == "order.paid"

    raw_session.expire_all()
    updated = raw_session.get(Payment, payment.id)
    assert updated.status == PaymentStatus.CAPTURED


def test_correct_amount_and_currency_mapping_persisted(api_client, raw_session, webhook_secret):
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id)

    payload = _payment_event_payload(
        "payment.captured", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}",
        amount_paise=123456, currency="INR",
    )
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    event_id = uuid.UUID(response.json()["event_id"])

    raw_session.expire_all()
    event = raw_session.get(PaymentEvent, event_id)
    assert event.amount == Decimal("1234.56")
    assert event.currency == "INR"


# --------------------------------------------------------------------
# Invalid signature -- rejected before any DB write
# --------------------------------------------------------------------

def test_invalid_signature_rejected(api_client, raw_session, webhook_secret):
    before = _count_payment_events(raw_session)
    payload = _payment_event_payload(
        "payment.captured", order_id="order_nonexistent", payment_id="pay_nonexistent", amount_paise=1000,
    )
    response = _post_webhook(api_client, payload, webhook_secret, bad_signature=True)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "WEBHOOK_VERIFICATION_FAILED"

    raw_session.expire_all()
    assert _count_payment_events(raw_session) == before


def test_missing_signature_header_rejected(api_client, raw_session, webhook_secret):
    payload = _payment_event_payload("payment.captured", order_id="order_x", payment_id="pay_x", amount_paise=1000)
    response = _post_webhook(api_client, payload, secret=None)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "WEBHOOK_VERIFICATION_FAILED"


def test_webhook_secret_not_configured_rejects_everything(api_client, raw_session):
    """If RAZORPAY_WEBHOOK_SECRET is unset, verify_webhook_signature always
    returns False -- there is no way to "trust" an unconfigured webhook,
    even with a technically well-formed signature header."""
    payload = _payment_event_payload("payment.captured", order_id="order_x", payment_id="pay_x", amount_paise=1000)
    body = json.dumps(payload).encode("utf-8")
    response = api_client.post(
        "/api/webhooks/razorpay",
        content=body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": _sign(body, "")},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "WEBHOOK_VERIFICATION_FAILED"


# --------------------------------------------------------------------
# Malformed payload -- valid signature, unparsable/unexpected shape
# --------------------------------------------------------------------

def test_malformed_json_body_rejected(api_client, raw_session, webhook_secret):
    raw_body = b"this is not json{{{"
    response = _post_webhook(api_client, payload={}, secret=webhook_secret, raw_body=raw_body)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_WEBHOOK_PAYLOAD"


def test_missing_event_field_rejected(api_client, raw_session, webhook_secret):
    payload = {"payload": {"payment": {"entity": {"id": "pay_x", "amount": 100, "currency": "INR"}}}}
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_WEBHOOK_PAYLOAD"


def test_missing_payload_object_rejected(api_client, raw_session, webhook_secret):
    payload = {"event": "payment.captured"}
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_WEBHOOK_PAYLOAD"


def test_neither_payment_nor_order_entity_rejected(api_client, raw_session, webhook_secret):
    payload = {"event": "payment.captured", "payload": {"refund": {"entity": {"id": "rfnd_x"}}}}
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_WEBHOOK_PAYLOAD"


# --------------------------------------------------------------------
# Duplicate webhook -- idempotent, never reprocessed
# --------------------------------------------------------------------

def test_duplicate_webhook_is_idempotent(api_client, raw_session, webhook_secret):
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id)
    event_id_header = f"evt_{uuid.uuid4().hex[:16]}"

    payload = _payment_event_payload(
        "payment.captured", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}", amount_paise=5000,
    )

    before = _count_payment_events(raw_session)
    first = _post_webhook(api_client, payload, webhook_secret, event_id=event_id_header)
    assert first.status_code == 200
    assert first.json()["duplicate"] is False

    raw_session.expire_all()
    after_first = _count_payment_events(raw_session)
    assert after_first == before + 1

    second = _post_webhook(api_client, payload, webhook_secret, event_id=event_id_header)
    assert second.status_code == 200
    assert second.json()["duplicate"] is True

    raw_session.expire_all()
    assert _count_payment_events(raw_session) == after_first  # no new row created


def test_duplicate_detection_works_without_event_id_header(api_client, raw_session, webhook_secret):
    """Without an X-Razorpay-Event-Id header, the deterministic fallback
    hash of (event, created_at, payload) must still dedupe an exact
    resend of the same body."""
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id)
    payload = _payment_event_payload(
        "payment.captured", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}", amount_paise=5000,
    )
    before = _count_payment_events(raw_session)
    first = _post_webhook(api_client, payload, webhook_secret)
    assert first.json()["duplicate"] is False
    second = _post_webhook(api_client, payload, webhook_secret)
    assert second.json()["duplicate"] is True

    raw_session.expire_all()
    assert _count_payment_events(raw_session) == before + 1


# --------------------------------------------------------------------
# Unsupported event -- safely acknowledged, no side effects
# --------------------------------------------------------------------

def test_unsupported_event_type_acknowledged_without_side_effects(api_client, raw_session, webhook_secret):
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    payment = _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id, status=PaymentStatus.CREATED)

    payload = _payment_event_payload(
        "refund.created", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}",
        amount_paise=5000, status="refunded",
    )
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    body = response.json()
    assert body["received"] is True
    assert body["payment_updated"] is False

    raw_session.expire_all()
    unchanged = raw_session.get(Payment, payment.id)
    assert unchanged.status == PaymentStatus.CREATED  # never touched by an unsupported event type


# --------------------------------------------------------------------
# Merchant scoping -- resolved server-side only, never from the client
# --------------------------------------------------------------------

def test_merchant_scoping_resolves_via_reference_id(api_client, raw_session, merchant_b, webhook_secret):
    merchant_b_id = merchant_b["merchant_id"]
    payment = _new_test_payment(raw_session, merchant_b_id, status=PaymentStatus.CREATED)

    payload = _payment_event_payload(
        "payment.captured", order_id=None, payment_id=f"pay_{uuid.uuid4().hex[:14]}", amount_paise=5000,
        notes={"revenuepilot_reference_id": str(payment.id)},
    )
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    event_id = uuid.UUID(response.json()["event_id"])

    raw_session.expire_all()
    event = raw_session.get(PaymentEvent, event_id)
    assert event.merchant_id == merchant_b_id
    updated_payment = raw_session.get(Payment, payment.id)
    assert updated_payment.status == PaymentStatus.CAPTURED
    # And NOT attributed to the demo merchant, even though it's the
    # implicit fallback for genuinely unmatched events.
    assert event.merchant_id != DEMO_ID


def test_merchant_scoping_resolves_via_razorpay_order_id_for_merchant_b(api_client, raw_session, merchant_b, webhook_secret):
    merchant_b_id = merchant_b["merchant_id"]
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    _new_test_payment(raw_session, merchant_b_id, razorpay_order_id=razorpay_order_id, status=PaymentStatus.CREATED)

    payload = _payment_event_payload(
        "payment.captured", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}", amount_paise=5000,
    )
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    event_id = uuid.UUID(response.json()["event_id"])

    raw_session.expire_all()
    event = raw_session.get(PaymentEvent, event_id)
    assert event.merchant_id == merchant_b_id


def test_unmatched_event_has_no_merchant_and_is_still_recorded(api_client, raw_session, webhook_secret):
    payload = _payment_event_payload(
        "payment.captured", order_id=f"order_unknown_{uuid.uuid4().hex[:10]}",
        payment_id=f"pay_unknown_{uuid.uuid4().hex[:10]}", amount_paise=5000,
    )
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    body = response.json()
    assert body["received"] is True
    assert body["payment_updated"] is False

    raw_session.expire_all()
    event = raw_session.get(PaymentEvent, uuid.UUID(body["event_id"]))
    assert event.merchant_id is None
    assert event.payment_id is None


# --------------------------------------------------------------------
# Never trusts a client-supplied merchant id, even if present
# --------------------------------------------------------------------

def test_client_supplied_merchant_id_in_payload_is_ignored(api_client, raw_session, merchant_b, webhook_secret):
    """Even if a malicious/buggy caller stuffs a merchant_id into notes
    or anywhere else in the payload, it must have zero effect -- the
    ONLY way merchant_id is ever resolved is via matching an existing
    Payment row (see app/modules/webhooks/service.py)."""
    razorpay_order_id = f"order_{uuid.uuid4().hex[:14]}"
    _new_test_payment(raw_session, DEMO_ID, razorpay_order_id=razorpay_order_id, status=PaymentStatus.CREATED)

    payload = _payment_event_payload(
        "payment.captured", order_id=razorpay_order_id, payment_id=f"pay_{uuid.uuid4().hex[:14]}",
        amount_paise=5000, notes={"merchant_id": str(merchant_b["merchant_id"])},
    )
    response = _post_webhook(api_client, payload, webhook_secret)
    assert response.status_code == 200
    event_id = uuid.UUID(response.json()["event_id"])

    raw_session.expire_all()
    event = raw_session.get(PaymentEvent, event_id)
    # Resolved via the real razorpay_order_id match (demo merchant's
    # payment), NOT the spoofed merchant_id in notes.
    assert event.merchant_id == DEMO_ID

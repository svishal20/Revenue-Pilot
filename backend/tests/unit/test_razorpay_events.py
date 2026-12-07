"""Phase 11 unit tests for Razorpay webhook payload normalization."""
from decimal import Decimal

import pytest

from app.modules.razorpay.events import MalformedWebhookPayloadError, normalize_event


def test_normalize_payment_captured():
    payload = {
        "event": "payment.captured",
        "payload": {"payment": {"entity": {
            "id": "pay_1", "order_id": "order_1", "amount": 52500, "currency": "INR", "status": "captured",
            "notes": {},
        }}},
        "created_at": 123,
    }
    normalized = normalize_event(payload, header_event_id="evt_1")
    assert normalized.event_type == "payment.captured"
    assert normalized.provider_event_id == "evt_1"
    assert normalized.provider_payment_id == "pay_1"
    assert normalized.provider_order_id == "order_1"
    assert normalized.amount == Decimal("525.00")
    assert normalized.currency == "INR"
    assert normalized.status == "captured"
    assert normalized.reference_id is None


def test_normalize_extracts_reference_id_from_notes():
    payload = {
        "event": "payment.captured",
        "payload": {"payment": {"entity": {
            "id": "pay_1", "order_id": None, "amount": 100, "currency": "INR", "status": "captured",
            "notes": {"revenuepilot_reference_id": "11111111-1111-1111-1111-111111111111"},
        }}},
    }
    normalized = normalize_event(payload, header_event_id="evt_2")
    assert normalized.reference_id == "11111111-1111-1111-1111-111111111111"


def test_normalize_order_paid_prefers_payment_entity_when_present():
    payload = {
        "event": "order.paid",
        "payload": {
            "order": {"entity": {"id": "order_1", "amount": 1000, "currency": "INR", "status": "paid"}},
            "payment": {"entity": {"id": "pay_1", "order_id": "order_1", "amount": 1000, "currency": "INR",
                                    "status": "captured"}},
        },
    }
    normalized = normalize_event(payload, header_event_id="evt_3")
    assert normalized.provider_payment_id == "pay_1"
    assert normalized.provider_order_id == "order_1"


def test_normalize_order_paid_without_payment_entity_falls_back_to_order():
    payload = {
        "event": "order.paid",
        "payload": {"order": {"entity": {"id": "order_2", "amount": 2000, "currency": "INR", "status": "paid"}}},
    }
    normalized = normalize_event(payload, header_event_id="evt_4")
    assert normalized.provider_payment_id is None
    assert normalized.provider_order_id == "order_2"
    assert normalized.amount == Decimal("20.00")


def test_normalize_fallback_event_id_deterministic_for_same_payload():
    payload = {
        "event": "payment.failed",
        "payload": {"payment": {"entity": {"id": "pay_1", "amount": 100, "currency": "INR", "status": "failed"}}},
        "created_at": 999,
    }
    first = normalize_event(payload, header_event_id=None)
    second = normalize_event(payload, header_event_id=None)
    assert first.provider_event_id == second.provider_event_id
    assert first.provider_event_id.startswith("sha256:")


def test_normalize_fallback_event_id_differs_for_different_payloads():
    a = normalize_event(
        {"event": "payment.failed", "payload": {"payment": {"entity": {"id": "pay_1"}}}, "created_at": 1},
        header_event_id=None,
    )
    b = normalize_event(
        {"event": "payment.failed", "payload": {"payment": {"entity": {"id": "pay_2"}}}, "created_at": 1},
        header_event_id=None,
    )
    assert a.provider_event_id != b.provider_event_id


@pytest.mark.parametrize("payload", [
    "not a dict",
    123,
    None,
    [],
])
def test_normalize_rejects_non_dict_payload(payload):
    with pytest.raises(MalformedWebhookPayloadError):
        normalize_event(payload, header_event_id=None)


def test_normalize_rejects_missing_event_field():
    with pytest.raises(MalformedWebhookPayloadError):
        normalize_event({"payload": {"payment": {"entity": {"id": "pay_1"}}}}, header_event_id=None)


def test_normalize_rejects_empty_event_field():
    with pytest.raises(MalformedWebhookPayloadError):
        normalize_event({"event": "", "payload": {}}, header_event_id=None)


def test_normalize_rejects_missing_payload_object():
    with pytest.raises(MalformedWebhookPayloadError):
        normalize_event({"event": "payment.captured"}, header_event_id=None)


def test_normalize_rejects_neither_payment_nor_order_entity():
    with pytest.raises(MalformedWebhookPayloadError):
        normalize_event(
            {"event": "payment.captured", "payload": {"refund": {"entity": {"id": "rfnd_1"}}}},
            header_event_id=None,
        )


def test_normalize_handles_missing_amount_gracefully():
    payload = {"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1"}}}}
    normalized = normalize_event(payload, header_event_id="evt_5")
    assert normalized.amount is None


def test_normalize_handles_non_numeric_amount_gracefully():
    payload = {
        "event": "payment.captured",
        "payload": {"payment": {"entity": {"id": "pay_1", "amount": "not-a-number"}}},
    }
    normalized = normalize_event(payload, header_event_id="evt_6")
    assert normalized.amount is None

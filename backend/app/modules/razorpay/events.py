"""
Normalizes a raw Razorpay webhook payload into a provider-agnostic
shape. Only the specific fields RevenuePilot actually needs are
extracted; the full raw body is never persisted (a Razorpay webhook
payload can carry merchant/customer-entered free text in `notes`, so
excluding the entire raw body keeps what's stored intentionally
minimal -- see app/models/payment_event.py).
"""
import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

# Only these event types drive a Payment status update. Razorpay sends
# many other event types (refund.*, order.notification.*, etc.) that
# this project's single revenue-recovery use case does not need --
# they are still safely acknowledged (never a 500/crash) but not
# specially handled, per the "only add events genuinely required" rule.
SUPPORTED_EVENT_TYPES = {"payment.failed", "payment.authorized", "payment.captured", "order.paid"}


class MalformedWebhookPayloadError(Exception):
    """The payload is valid JSON but not a shape this handler can safely interpret."""


@dataclass(frozen=True)
class NormalizedPaymentEvent:
    event_type: str
    provider_event_id: str
    provider_payment_id: str | None
    provider_order_id: str | None
    amount: Decimal | None
    currency: str | None
    status: str | None
    # RevenuePilot's own Payment.id (as a string), if this event
    # resulted from a Payment Link RevenuePilot created (see
    # RazorpayAdapter.create_payment_link's `notes`) -- the most
    # reliable way to match a recovery payment back to its origin,
    # since it never depends on Razorpay's own id allocation.
    reference_id: str | None = None
    notes: dict = field(default_factory=dict)


def _to_decimal_amount(paise: Any) -> Decimal | None:
    if paise is None:
        return None
    try:
        return Decimal(int(paise)) / Decimal(100)
    except (TypeError, ValueError):
        return None


def _extract_entities(payload: dict) -> tuple[dict, dict]:
    payload_section = payload.get("payload")
    if not isinstance(payload_section, dict):
        raise MalformedWebhookPayloadError("Webhook payload is missing a 'payload' object.")

    def _entity(key: str) -> dict:
        section = payload_section.get(key)
        if not isinstance(section, dict):
            return {}
        entity = section.get("entity")
        return entity if isinstance(entity, dict) else {}

    return _entity("payment"), _entity("order")


def _fallback_event_id(payload: dict) -> str:
    """
    Deterministic fallback used when Razorpay doesn't send an
    `X-Razorpay-Event-Id` header. The same (event, payload) always
    yields the same id, so a retried delivery of the exact same event
    still dedupes correctly against app.models.payment_event's unique
    constraint.
    """
    key_material = json.dumps(
        {"event": payload.get("event"), "created_at": payload.get("created_at"), "payload": payload.get("payload")},
        sort_keys=True,
        default=str,
    )
    return "sha256:" + hashlib.sha256(key_material.encode("utf-8")).hexdigest()


def normalize_event(payload: Any, header_event_id: str | None) -> NormalizedPaymentEvent:
    if not isinstance(payload, dict):
        raise MalformedWebhookPayloadError("Webhook payload must be a JSON object.")

    event_type = payload.get("event")
    if not isinstance(event_type, str) or not event_type:
        raise MalformedWebhookPayloadError("Webhook payload is missing a non-empty 'event' field.")

    payment, order = _extract_entities(payload)
    if not payment and not order:
        raise MalformedWebhookPayloadError("Webhook payload contains neither a payment nor an order entity.")

    primary = payment or order
    notes = primary.get("notes") if isinstance(primary.get("notes"), dict) else {}
    reference_id = notes.get("revenuepilot_reference_id") if notes else primary.get("reference_id")

    provider_event_id = header_event_id or _fallback_event_id(payload)

    return NormalizedPaymentEvent(
        event_type=event_type,
        provider_event_id=provider_event_id,
        provider_payment_id=payment.get("id"),
        provider_order_id=payment.get("order_id") or order.get("id"),
        amount=_to_decimal_amount(primary.get("amount")),
        currency=primary.get("currency"),
        status=primary.get("status"),
        reference_id=str(reference_id) if reference_id else None,
        notes=notes,
    )

"""
Phase 11 webhook ingestion. This is the ONLY place a Razorpay webhook
becomes a RevenuePilot record -- signature verification, idempotent
persistence, and merchant resolution all happen here before anything
about the event's contents is trusted.

MERCHANT SCOPING: a webhook payload never carries (and is never
trusted for) a RevenuePilot merchant id. The merchant is resolved
exclusively by matching the event back to a Payment row RevenuePilot
already owns -- by RevenuePilot's own reference_id (most reliable,
since RevenuePilot chose it), then by Razorpay's payment id, then by
Razorpay's order id. If no match is found, the event is still recorded
(for audit/debugging) with merchant_id=NULL and is never returned by
any merchant-scoped endpoint.
"""
import json
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import InvalidWebhookPayloadError, WebhookVerificationError
from app.models.enums import ActorType, PaymentStatus
from app.models.payment import Payment
from app.models.payment_event import PaymentEvent
from app.modules.audit.service import record_audit_log
from app.modules.razorpay.adapter import verify_webhook_signature
from app.modules.razorpay.events import (
    SUPPORTED_EVENT_TYPES,
    MalformedWebhookPayloadError,
    NormalizedPaymentEvent,
    normalize_event,
)

# order.paid confirms the order was fully settled -- treated as the
# same terminal "money received" state as payment.captured for our
# internal Payment record. There is deliberately no separate status
# for it; PaymentStatus is the existing Phase 2 state machine and is
# reused as-is, per the "do not create duplicate state systems" rule.
_PAYMENT_STATUS_BY_EVENT = {
    "payment.failed": PaymentStatus.FAILED,
    "payment.authorized": PaymentStatus.AUTHORIZED,
    "payment.captured": PaymentStatus.CAPTURED,
    "order.paid": PaymentStatus.CAPTURED,
}


def _find_matching_payment(db: Session, normalized: NormalizedPaymentEvent) -> Payment | None:
    if normalized.reference_id:
        try:
            payment = db.get(Payment, UUID(normalized.reference_id))
        except (ValueError, TypeError):
            payment = None
        if payment is not None:
            return payment

    conditions = []
    if normalized.provider_payment_id:
        conditions.append(Payment.razorpay_payment_id == normalized.provider_payment_id)
    if normalized.provider_order_id:
        conditions.append(Payment.razorpay_order_id == normalized.provider_order_id)
    if not conditions:
        return None
    return db.execute(select(Payment).where(or_(*conditions)).limit(1)).scalar_one_or_none()


def process_razorpay_webhook(
    db: Session,
    *,
    raw_body: bytes,
    signature: str | None,
    webhook_secret: str,
    header_event_id: str | None,
) -> dict:
    """
    Raises WebhookVerificationError (invalid/missing signature) or
    InvalidWebhookPayloadError (valid signature, unparsable/unexpected
    payload shape) -- the router maps both to a clean 400 response via
    the existing AppError machinery. Never raises for a well-formed,
    correctly-signed payload describing an event type this project
    doesn't specially handle; that is simply recorded and acknowledged.
    """
    if not verify_webhook_signature(raw_body, signature, webhook_secret):
        raise WebhookVerificationError("Invalid Razorpay webhook signature.")

    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise InvalidWebhookPayloadError("Webhook payload is not valid JSON.") from exc

    try:
        normalized = normalize_event(payload, header_event_id)
    except MalformedWebhookPayloadError as exc:
        raise InvalidWebhookPayloadError(str(exc)) from exc

    now = datetime.now(timezone.utc)

    existing = db.execute(
        select(PaymentEvent).where(
            PaymentEvent.provider == "razorpay",
            PaymentEvent.provider_event_id == normalized.provider_event_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        # Idempotent no-op: Razorpay explicitly documents that the same
        # webhook event can be delivered more than once (e.g. retried
        # after a slow response). Never reprocess -- just re-acknowledge.
        return {"received": True, "duplicate": True, "event_id": str(existing.id)}

    matched_payment = _find_matching_payment(db, normalized)
    merchant_id = matched_payment.merchant_id if matched_payment is not None else None

    event = PaymentEvent(
        merchant_id=merchant_id,
        provider="razorpay",
        provider_event_id=normalized.provider_event_id,
        event_type=normalized.event_type,
        provider_payment_id=normalized.provider_payment_id,
        provider_order_id=normalized.provider_order_id,
        amount=normalized.amount,
        currency=normalized.currency,
        status=normalized.status,
        payment_id=matched_payment.id if matched_payment is not None else None,
        metadata_json={"reference_id": normalized.reference_id} if normalized.reference_id else {},
        received_at=now,
    )
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        # Lost a race with a concurrent delivery of the exact same
        # event (two near-simultaneous webhook deliveries) -- the
        # other request's insert already won the unique constraint;
        # treat this one as the same safe idempotent duplicate-ack path.
        db.rollback()
        return {"received": True, "duplicate": True}

    payment_updated = False
    if normalized.event_type in SUPPORTED_EVENT_TYPES and matched_payment is not None:
        new_status = _PAYMENT_STATUS_BY_EVENT.get(normalized.event_type)
        if new_status is not None:
            matched_payment.status = new_status
            if normalized.provider_payment_id:
                matched_payment.razorpay_payment_id = normalized.provider_payment_id
            if normalized.provider_order_id:
                matched_payment.razorpay_order_id = normalized.provider_order_id
            matched_payment.raw_webhook_ref = str(event.id)
            payment_updated = True

    event.processed_at = datetime.now(timezone.utc)

    if merchant_id is not None:
        record_audit_log(
            db,
            merchant_id,
            actor_type=ActorType.SYSTEM,
            event_type="razorpay_webhook_received",
            entity_type="payment_event",
            entity_id=str(event.id),
            metadata={
                "razorpay_event_type": normalized.event_type,
                "provider_payment_id": normalized.provider_payment_id,
                "provider_order_id": normalized.provider_order_id,
                "payment_updated": payment_updated,
            },
        )

    db.commit()
    db.refresh(event)
    return {
        "received": True,
        "duplicate": False,
        "event_id": str(event.id),
        "event_type": normalized.event_type,
        "payment_updated": payment_updated,
    }

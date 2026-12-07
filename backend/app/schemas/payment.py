from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import PaymentStatus


class PaymentOut(BaseModel):
    """
    Deliberately excludes idempotency_key and raw_webhook_ref (internal
    dedup/reference fields, not needed by API consumers) and never
    includes any Razorpay secret -- there is none in the database to
    begin with; only non-sensitive Razorpay identifiers are stored.
    """
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID
    status: PaymentStatus
    amount: Decimal
    razorpay_order_id: str | None
    razorpay_payment_id: str | None
    razorpay_payment_link_id: str | None
    created_at: datetime


class RecoveryOpportunityOut(BaseModel):
    """
    Phase 14: the SAME deterministic ranking
    (app.modules.payments.recovery.get_recovery_candidates) the Phase
    12 AI agent's `get_recovery_opportunities` tool reads -- exposed
    directly over REST so the frontend can show real recovery
    opportunities without depending on AI_API_KEY/OpenAI being
    configured at all (the "AI unavailable" fallback requirement).
    `recovery_score` is a ranking heuristic (value + recency), never a
    probability or guarantee of actual recovery.
    """
    payment_id: UUID
    order_id: UUID
    customer_id: UUID | None
    customer_name: str | None
    customer_segment: str | None
    customer_lifetime_value: Decimal | None
    amount: Decimal
    failed_at: datetime
    recovery_score: Decimal

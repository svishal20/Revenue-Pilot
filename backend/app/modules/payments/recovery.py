"""
Phase 12 revenue-recovery ranking: turns the pool of FAILED payments
into a ranked list of recovery candidates. Deterministic, no LLM
involved -- the AI Revenue Recovery Agent's `get_recovery_opportunities`
tool (app/modules/agent/tools.py) reads this directly, exactly like the
Phase 5 detection engine reads Phase 4's growth signals. Also used by
the Phase 14 dashboard recovery metrics, so the same ranking the agent
reasons about is what the dashboard shows.

SCORING FORMULA (documented, not a black box):

    recovery_score = 0.6 * value_score + 0.4 * recency_score

value_score:   the failed payment's amount as a percentage of the
               single highest failed-payment amount in the candidate
               pool (0-100). The highest-value failed payment in the
               pool always scores 100 on this component.
recency_score: 100 for a failure within the last 24h, decaying
               linearly to 0 at 30 days old (floored at 0 beyond that)
               -- a very old failed payment is deprioritized even if
               its amount is high, since the customer may have already
               resolved it elsewhere or the order context is stale.

This is a ranking heuristic, not a probability of actual recovery --
callers must never present `recovery_score` as a guaranteed outcome.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.enums import PaymentStatus
from app.models.order import Order
from app.models.payment import Payment


def compute_recovery_charge_amount(
    payment_amount: Decimal, discount_percent: Decimal, discount_amount: Decimal
) -> Decimal:
    """
    The amount a recovery action should actually charge the customer --
    the SAME formula used to compute `expected_recovery` in
    app.modules.agent.tools.propose_recovery_action, and the amount
    app.modules.execution.service passes to
    RazorpayAdapter.create_payment_link for a LIVE PAYMENT_RECOVERY
    execution. Defined once here so the AI's preview estimate and the
    real Razorpay Payment Link amount can never silently drift apart.
    """
    charge = payment_amount - discount_amount
    if discount_percent > 0:
        charge = charge * (Decimal("1") - discount_percent / Decimal("100"))
    return max(charge, Decimal("0")).quantize(Decimal("0.01"))

RECENCY_FULL_SCORE_HOURS = 24
RECENCY_ZERO_SCORE_DAYS = 30
# Bounded candidate pool considered before ranking -- ranking itself
# happens in Python below (not the DB), so this keeps memory/CPU cost
# predictable even for a merchant with a very large failed-payment backlog.
MAX_CANDIDATE_POOL = 200


@dataclass(frozen=True)
class RecoveryCandidate:
    payment_id: UUID
    order_id: UUID
    customer_id: UUID | None
    customer_name: str | None
    customer_segment: str | None
    customer_lifetime_value: Decimal | None
    amount: Decimal
    failed_at: datetime
    recovery_score: Decimal


def _recency_score(failed_at: datetime, now: datetime) -> Decimal:
    age_hours = Decimal(max((now - failed_at).total_seconds(), 0)) / Decimal(3600)
    if age_hours <= RECENCY_FULL_SCORE_HOURS:
        return Decimal("100")
    total_decay_hours = Decimal(RECENCY_ZERO_SCORE_DAYS * 24 - RECENCY_FULL_SCORE_HOURS)
    decayed = Decimal("100") * (Decimal("1") - (age_hours - RECENCY_FULL_SCORE_HOURS) / total_decay_hours)
    return max(decayed, Decimal("0"))


def get_recovery_candidates(db: Session, merchant_id: UUID, limit: int = 10) -> list[RecoveryCandidate]:
    stmt = (
        select(Payment, Order.customer_id, Customer.name, Customer.segment, Customer.lifetime_value)
        .join(Order, Payment.order_id == Order.id)
        .outerjoin(Customer, Order.customer_id == Customer.id)
        .where(Payment.merchant_id == merchant_id, Payment.status == PaymentStatus.FAILED)
        .order_by(Payment.created_at.desc())
        .limit(MAX_CANDIDATE_POOL)
    )
    rows = db.execute(stmt).all()
    if not rows:
        return []

    now = datetime.now(timezone.utc)
    max_amount = max((row[0].amount for row in rows), default=Decimal("0")) or Decimal("1")

    candidates: list[RecoveryCandidate] = []
    for payment, customer_id, customer_name, segment, ltv in rows:
        value_score = (payment.amount / max_amount) * Decimal("100")
        recency = _recency_score(payment.created_at, now)
        score = (Decimal("0.6") * value_score + Decimal("0.4") * recency).quantize(Decimal("0.01"))
        candidates.append(RecoveryCandidate(
            payment_id=payment.id,
            order_id=payment.order_id,
            customer_id=customer_id,
            customer_name=customer_name,
            customer_segment=segment.value if segment else None,
            customer_lifetime_value=ltv,
            amount=payment.amount,
            failed_at=payment.created_at,
            recovery_score=score,
        ))

    candidates.sort(key=lambda c: c.recovery_score, reverse=True)
    return candidates[:limit]

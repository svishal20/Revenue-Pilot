"""Payment data access, scoped by merchant_id."""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import PaymentStatus
from app.models.order import Order
from app.models.payment import Payment
from app.schemas.common import PaginationParams


def list_payments(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    status: PaymentStatus | None = None,
) -> tuple[list[Payment], int]:
    conditions = [Payment.merchant_id == merchant_id]
    if status:
        conditions.append(Payment.status == status)

    total = db.execute(select(func.count()).select_from(Payment).where(*conditions)).scalar_one()
    stmt = (
        select(Payment)
        .where(*conditions)
        .order_by(Payment.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_payment(db: Session, merchant_id: UUID, payment_id: UUID) -> Payment | None:
    stmt = select(Payment).where(Payment.merchant_id == merchant_id, Payment.id == payment_id)
    return db.execute(stmt).scalar_one_or_none()


def list_failed_payments(db: Session, merchant_id: UUID, limit: int = 10) -> list[Payment]:
    """
    Failed payment attempts for this merchant, most recent first -- the
    raw candidate pool the Phase 12 AI Revenue Recovery Agent's
    `get_failed_payments` tool reads (and the input
    app.modules.payments.recovery ranks by value+recency for
    `get_recovery_opportunities`). Ordered by created_at desc, not
    amount, so "recent" genuinely means recent; value-based ranking
    happens in recovery.py instead.
    """
    stmt = (
        select(Payment)
        .where(Payment.merchant_id == merchant_id, Payment.status == PaymentStatus.FAILED)
        .order_by(Payment.created_at.desc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


def list_customer_payments(db: Session, merchant_id: UUID, customer_id: UUID, limit: int = 10) -> list[Payment]:
    """A specific customer's payment attempts across ALL statuses (not
    just failed) -- lets the AI agent see e.g. "this customer failed
    twice before succeeding," which order status alone doesn't show."""
    stmt = (
        select(Payment)
        .join(Order, Payment.order_id == Order.id)
        .where(Payment.merchant_id == merchant_id, Order.customer_id == customer_id)
        .order_by(Payment.created_at.desc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())

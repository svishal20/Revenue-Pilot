"""
Revenue analytics -- pure SQL aggregation, no Python-side iteration
over raw order rows. Every figure is computed from PAID orders unless
explicitly a payment-status breakdown.
"""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import OrderStatus, PaymentStatus
from app.models.order import Order
from app.models.payment import Payment
from app.modules.analytics.periods import ResolvedPeriod


def _safe_pct_growth(current: Decimal, previous: Decimal) -> Decimal | None:
    """
    Returns None (not a number, not Infinity) when there is no previous-
    period baseline to compare against -- callers must render this as
    "not available", never as 0% (misleading: implies no growth) or an
    error.
    """
    if previous == 0:
        return None
    return ((current - previous) / previous * 100).quantize(Decimal("0.01"))


def get_revenue_summary(db: Session, merchant_id: UUID, period: ResolvedPeriod) -> dict:
    current = db.execute(
        select(
            func.coalesce(func.sum(Order.total), 0),
            func.count(),
            func.coalesce(func.avg(Order.total), 0),
        )
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
    ).one()
    total_revenue, order_count, avg_order_value = current

    previous_revenue = db.execute(
        select(func.coalesce(func.sum(Order.total), 0))
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.previous_start, Order.created_at < period.previous_end,
        )
    ).scalar_one()

    growth_rate = _safe_pct_growth(Decimal(total_revenue), Decimal(previous_revenue))

    payment_rows = db.execute(
        select(Payment.status, func.count(), func.coalesce(func.sum(Payment.amount), 0))
        .where(
            Payment.merchant_id == merchant_id,
            Payment.created_at >= period.start, Payment.created_at <= period.end,
        )
        .group_by(Payment.status)
    ).all()
    payment_breakdown = [
        {"status": status.value, "count": count, "amount": Decimal(amount)}
        for status, count, amount in payment_rows
    ]

    return {
        "total_revenue": Decimal(total_revenue),
        "order_count": order_count,
        "average_order_value": Decimal(avg_order_value).quantize(Decimal("0.01")),
        "previous_period_revenue": Decimal(previous_revenue),
        "growth_rate_percent": growth_rate,
        "payment_status_breakdown": payment_breakdown,
    }


def get_revenue_series(db: Session, merchant_id: UUID, period: ResolvedPeriod, granularity: str) -> list[dict]:
    """granularity is one of 'day', 'week', 'month' -- validated by the router/schema layer."""
    bucket = func.date_trunc(granularity, Order.created_at)
    rows = db.execute(
        select(bucket.label("bucket"), func.sum(Order.total), func.count())
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
        .group_by(bucket)
        .order_by(bucket)
    ).all()
    return [
        {"date": bucket_dt.date().isoformat(), "revenue": Decimal(revenue), "order_count": count}
        for bucket_dt, revenue, count in rows
    ]

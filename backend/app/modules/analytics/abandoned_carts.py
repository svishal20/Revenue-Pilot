"""Abandoned cart analytics -- pure SQL aggregation."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.enums import OrderStatus
from app.models.order import Order
from app.modules.analytics.periods import ResolvedPeriod

# Age buckets are computed relative to NOW (current staleness of the
# backlog), independent of whatever period filter the caller used for
# the count/value summary -- a cart abandoned 40 days ago is still 40
# days stale regardless of which reporting window you're looking at.
AGE_BUCKET_LABELS = ["0-1d", "1-3d", "3-7d", "7-30d", "30d+"]


def get_abandoned_cart_summary(db: Session, merchant_id: UUID, period: ResolvedPeriod) -> dict:
    count, total_value = db.execute(
        select(func.count(), func.coalesce(func.sum(Order.total), 0)).where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.CART_ABANDONED,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
    ).one()

    threshold = db.execute(
        select(func.percentile_cont(0.75).within_group(Order.total)).where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.CART_ABANDONED,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
    ).scalar_one()

    high_value_count, high_value_total = 0, Decimal("0")
    if threshold is not None:
        high_value_count, high_value_total = db.execute(
            select(func.count(), func.coalesce(func.sum(Order.total), 0)).where(
                Order.merchant_id == merchant_id, Order.status == OrderStatus.CART_ABANDONED,
                Order.created_at >= period.start, Order.created_at <= period.end,
                Order.total >= threshold,
            )
        ).one()

    return {
        "count": count,
        "total_value": Decimal(total_value),
        "high_value_count": high_value_count,
        "high_value_total": Decimal(high_value_total),
        # The raw recoverable ceiling -- NOT an assumed conversion rate
        # applied to it. We never fabricate a "expected recovery %"
        # since that would be a modeled guess presented as measured fact.
        "recovery_opportunity_value": Decimal(total_value),
    }


def get_abandoned_cart_age_buckets(db: Session, merchant_id: UUID) -> list[dict]:
    """Current staleness of the ENTIRE abandoned-cart backlog (not period-bound)."""
    now = datetime.now(timezone.utc)
    age_days = func.extract("epoch", now - Order.created_at) / 86400.0

    bucket_expr = case(
        (age_days < 1, "0-1d"),
        (age_days < 3, "1-3d"),
        (age_days < 7, "3-7d"),
        (age_days < 30, "7-30d"),
        else_="30d+",
    )
    rows = db.execute(
        select(bucket_expr.label("bucket"), func.count(), func.coalesce(func.sum(Order.total), 0))
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.CART_ABANDONED)
        .group_by(bucket_expr)
    ).all()
    by_bucket = {bucket: (count, Decimal(total)) for bucket, count, total in rows}
    return [
        {"bucket": label, "count": by_bucket.get(label, (0, Decimal("0")))[0], "total_value": by_bucket.get(label, (0, Decimal("0")))[1]}
        for label in AGE_BUCKET_LABELS
    ]

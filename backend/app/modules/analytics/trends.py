"""Multi-metric time series for the /api/analytics/trends endpoint."""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.enums import OrderStatus
from app.models.order import Order
from app.modules.analytics.periods import ResolvedPeriod


def get_trends(db: Session, merchant_id: UUID, period: ResolvedPeriod, granularity: str) -> dict:
    revenue_bucket = func.date_trunc(granularity, Order.created_at)
    revenue_rows = db.execute(
        select(revenue_bucket.label("bucket"), func.coalesce(func.sum(Order.total), 0), func.count())
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
        .group_by(revenue_bucket).order_by(revenue_bucket)
    ).all()

    customer_bucket = func.date_trunc(granularity, Customer.first_order_at)
    new_customer_rows = db.execute(
        select(customer_bucket.label("bucket"), func.count())
        .where(
            Customer.merchant_id == merchant_id,
            Customer.first_order_at >= period.start, Customer.first_order_at <= period.end,
        )
        .group_by(customer_bucket).order_by(customer_bucket)
    ).all()

    return {
        "revenue": [
            {"date": bucket.date().isoformat(), "value": Decimal(rev)} for bucket, rev, _cnt in revenue_rows
        ],
        "orders": [
            {"date": bucket.date().isoformat(), "value": cnt} for bucket, _rev, cnt in revenue_rows
        ],
        "new_customers": [
            {"date": bucket.date().isoformat(), "value": cnt} for bucket, cnt in new_customer_rows
        ],
    }

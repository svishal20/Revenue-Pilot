"""Customer analytics -- pure SQL aggregation."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.enums import OrderStatus
from app.models.order import Order
from app.modules.analytics.periods import ResolvedPeriod

AT_RISK_INACTIVITY_DAYS = 60
HIGH_VALUE_PERCENTILE = 0.90


def get_customer_summary(db: Session, merchant_id: UUID, period: ResolvedPeriod) -> dict:
    total_customers = db.execute(
        select(func.count()).select_from(Customer).where(Customer.merchant_id == merchant_id)
    ).scalar_one()

    new_customers = db.execute(
        select(func.count()).select_from(Customer).where(
            Customer.merchant_id == merchant_id,
            Customer.first_order_at >= period.start, Customer.first_order_at <= period.end,
        )
    ).scalar_one()

    ever_paid, active_in_period = db.execute(
        select(
            func.count(func.distinct(Order.customer_id)),
            func.count(func.distinct(
                case((Order.created_at.between(period.start, period.end), Order.customer_id))
            )),
        ).where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
    ).one()
    inactive_customers = max(ever_paid - active_in_period, 0)

    repeat_customers = db.execute(
        select(func.count()).select_from(
            select(Order.customer_id)
            .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
            .group_by(Order.customer_id)
            .having(func.count() > 1)
            .subquery()
        )
    ).scalar_one()

    total_paid_orders = db.execute(
        select(func.count()).select_from(Order)
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
    ).scalar_one()
    purchase_frequency = (
        Decimal(total_paid_orders) / Decimal(ever_paid) if ever_paid > 0 else Decimal("0")
    ).quantize(Decimal("0.01"))

    avg_ltv = db.execute(
        select(func.coalesce(func.avg(Customer.lifetime_value), 0)).where(Customer.merchant_id == merchant_id)
    ).scalar_one()

    percentile_threshold = db.execute(
        select(func.percentile_cont(HIGH_VALUE_PERCENTILE).within_group(Customer.lifetime_value))
        .where(Customer.merchant_id == merchant_id, Customer.lifetime_value > 0)
    ).scalar_one()
    high_value_count = 0
    if percentile_threshold is not None:
        high_value_count = db.execute(
            select(func.count()).select_from(Customer).where(
                Customer.merchant_id == merchant_id, Customer.lifetime_value >= percentile_threshold,
            )
        ).scalar_one()

    at_risk_cutoff = datetime.now(timezone.utc) - timedelta(days=AT_RISK_INACTIVITY_DAYS)
    at_risk_count = db.execute(
        select(func.count()).select_from(
            select(Order.customer_id)
            .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
            .group_by(Order.customer_id)
            .having(func.count() >= 2, func.max(Order.created_at) < at_risk_cutoff)
            .subquery()
        )
    ).scalar_one()

    return {
        "total_customers": total_customers,
        "new_customers": new_customers,
        "repeat_customers": repeat_customers,
        "active_customers": active_in_period,
        "inactive_customers": inactive_customers,
        "purchase_frequency": purchase_frequency,
        "average_lifetime_value": Decimal(avg_ltv).quantize(Decimal("0.01")),
        "high_value_customer_count": high_value_count,
        "at_risk_candidate_count": at_risk_count,
    }

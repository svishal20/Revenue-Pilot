"""Composes the /api/analytics/overview response from the other analytics modules."""
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.analytics.abandoned_carts import get_abandoned_cart_age_buckets, get_abandoned_cart_summary
from app.modules.analytics.customers import get_customer_summary
from app.modules.analytics.periods import ResolvedPeriod
from app.modules.analytics.revenue import get_revenue_summary


def get_overview(db: Session, merchant_id: UUID, period: ResolvedPeriod) -> dict:
    revenue = get_revenue_summary(db, merchant_id, period)
    customers = get_customer_summary(db, merchant_id, period)
    abandoned = get_abandoned_cart_summary(db, merchant_id, period)
    abandoned["age_buckets"] = get_abandoned_cart_age_buckets(db, merchant_id)
    return {"revenue": revenue, "customers": customers, "abandoned_carts": abandoned}

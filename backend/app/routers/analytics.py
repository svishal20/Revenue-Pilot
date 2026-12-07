from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.db.session import get_db
from app.modules.analytics import customers as customers_analytics
from app.modules.analytics import overview as overview_analytics
from app.modules.analytics import products as products_analytics
from app.modules.analytics import revenue as revenue_analytics
from app.modules.analytics import signals as signals_analytics
from app.modules.analytics import trends as trends_analytics
from app.modules.analytics.periods import ResolvedPeriod, resolve_period
from app.schemas.analytics import (
    CustomerAnalyticsOut,
    OpportunitiesAnalyticsOut,
    OverviewOut,
    PeriodOut,
    ProductAnalyticsOut,
    RevenueAnalyticsOut,
    TrendsOut,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _period_out(period: ResolvedPeriod) -> PeriodOut:
    return PeriodOut(label=period.label, start=period.start, end=period.end, days=period.days)


@router.get("/overview", response_model=OverviewOut)
def get_overview(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    period: ResolvedPeriod = Depends(resolve_period),
):
    data = overview_analytics.get_overview(db, merchant.id, period)
    return OverviewOut(period=_period_out(period), **data)


@router.get("/revenue", response_model=RevenueAnalyticsOut)
def get_revenue(
    granularity: str = Query("day", pattern="^(day|week|month)$"),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    period: ResolvedPeriod = Depends(resolve_period),
):
    summary = revenue_analytics.get_revenue_summary(db, merchant.id, period)
    series = revenue_analytics.get_revenue_series(db, merchant.id, period, granularity)
    return RevenueAnalyticsOut(period=_period_out(period), summary=summary, series=series)


@router.get("/customers", response_model=CustomerAnalyticsOut)
def get_customers(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    period: ResolvedPeriod = Depends(resolve_period),
):
    summary = customers_analytics.get_customer_summary(db, merchant.id, period)
    return CustomerAnalyticsOut(period=_period_out(period), summary=summary)


@router.get("/products", response_model=ProductAnalyticsOut)
def get_products(
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    period: ResolvedPeriod = Depends(resolve_period),
):
    top_by_revenue = products_analytics.get_top_products_by_revenue(db, merchant.id, period, limit=limit)
    top_by_units = products_analytics.get_top_products_by_units(db, merchant.id, period, limit=limit)
    lowest = products_analytics.get_lowest_performing_products(db, merchant.id, period, limit=limit)
    contribution = products_analytics.get_product_contribution(db, merchant.id, period, limit=limit)
    avg_price = products_analytics.get_average_selling_price(db, merchant.id, period)
    cross_sell_pairs = products_analytics.get_top_cross_sell_pairs(db, merchant.id, limit=limit)

    top_ids = [p["product_id"] for p in top_by_revenue[:5]]
    trend = products_analytics.get_product_revenue_trend(db, merchant.id, period, top_ids)

    return ProductAnalyticsOut(
        period=_period_out(period),
        top_by_revenue=top_by_revenue,
        top_by_units=top_by_units,
        lowest_performing=lowest,
        contribution=contribution,
        average_selling_price=avg_price,
        cross_sell_pairs=cross_sell_pairs,
        revenue_trend=trend,
    )


@router.get("/opportunities", response_model=OpportunitiesAnalyticsOut)
def get_opportunities(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    period: ResolvedPeriod = Depends(resolve_period),
):
    """
    Deterministic, analytics-derived growth signals computed on demand
    from real data. These are NOT the AI agent and NOT persisted to the
    `opportunities` table -- that is Phase 5's job.
    """
    signals = signals_analytics.generate_growth_signals(db, merchant.id, period)
    return OpportunitiesAnalyticsOut(period=_period_out(period), signals=signals)


@router.get("/trends", response_model=TrendsOut)
def get_trends(
    granularity: str = Query("day", pattern="^(day|week|month)$"),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    period: ResolvedPeriod = Depends(resolve_period),
):
    data = trends_analytics.get_trends(db, merchant.id, period, granularity)
    return TrendsOut(period=_period_out(period), granularity=granularity, **data)

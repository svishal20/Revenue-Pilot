from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class PeriodOut(BaseModel):
    label: str
    start: datetime
    end: datetime
    days: int


class PaymentStatusAmountOut(BaseModel):
    status: str
    count: int
    amount: Decimal


class RevenueSummaryOut(BaseModel):
    total_revenue: Decimal
    order_count: int
    average_order_value: Decimal
    previous_period_revenue: Decimal
    growth_rate_percent: Decimal | None  # None when there is no previous-period baseline
    payment_status_breakdown: list[PaymentStatusAmountOut]


class RevenuePointOut(BaseModel):
    date: str
    revenue: Decimal
    order_count: int


class RevenueAnalyticsOut(BaseModel):
    period: PeriodOut
    summary: RevenueSummaryOut
    series: list[RevenuePointOut]


class CustomerSummaryOut(BaseModel):
    total_customers: int
    new_customers: int
    repeat_customers: int
    active_customers: int
    inactive_customers: int
    purchase_frequency: Decimal
    average_lifetime_value: Decimal
    high_value_customer_count: int
    at_risk_candidate_count: int


class CustomerAnalyticsOut(BaseModel):
    period: PeriodOut
    summary: CustomerSummaryOut


class ProductMetricOut(BaseModel):
    product_id: UUID
    name: str
    category: str
    units_sold: int
    revenue: Decimal


class ProductContributionOut(ProductMetricOut):
    contribution_percent: Decimal


class CrossSellPairOut(BaseModel):
    product_id: UUID
    product_name: str
    related_product_id: UUID
    related_product_name: str
    relation_type: str
    strength_score: Decimal


class ProductRevenueTrendPointOut(BaseModel):
    date: str
    revenue: Decimal


class ProductAnalyticsOut(BaseModel):
    period: PeriodOut
    top_by_revenue: list[ProductMetricOut]
    top_by_units: list[ProductMetricOut]
    lowest_performing: list[ProductMetricOut]
    contribution: list[ProductContributionOut]
    average_selling_price: Decimal
    cross_sell_pairs: list[CrossSellPairOut]
    revenue_trend: dict[str, list[ProductRevenueTrendPointOut]]


class AgeBucketOut(BaseModel):
    bucket: str
    count: int
    total_value: Decimal


class AbandonedCartSummaryOut(BaseModel):
    count: int
    total_value: Decimal
    high_value_count: int
    high_value_total: Decimal
    recovery_opportunity_value: Decimal
    age_buckets: list[AgeBucketOut]


class OverviewOut(BaseModel):
    period: PeriodOut
    revenue: RevenueSummaryOut
    customers: CustomerSummaryOut
    abandoned_carts: AbandonedCartSummaryOut


class GrowthSignalOut(BaseModel):
    type: str
    title: str
    description: str
    priority: str
    confidence: Decimal
    supporting_metric: dict
    estimated_revenue_impact: Decimal
    customer_ids: list[UUID]
    product_ids: list[UUID]
    evidence: dict
    generated_at: datetime


class OpportunitiesAnalyticsOut(BaseModel):
    period: PeriodOut
    signals: list[GrowthSignalOut]


class TrendPointOut(BaseModel):
    date: str
    value: Decimal | int


class TrendsOut(BaseModel):
    period: PeriodOut
    granularity: str
    revenue: list[TrendPointOut]
    orders: list[TrendPointOut]
    new_customers: list[TrendPointOut]

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.order import OrderOut


class TopProductOut(BaseModel):
    product_id: UUID
    name: str
    quantity_sold: int
    revenue: Decimal


class PaymentStatusBreakdownOut(BaseModel):
    status: str
    count: int


class DashboardSummaryOut(BaseModel):
    """
    Only figures that are honestly computable from today's data are
    included. Fields like "AI-attributed revenue" or "potential
    recoverable revenue" are intentionally NOT here yet -- those require
    the opportunity detection engine (a later phase) and would be
    fabricated numbers if included now.
    """
    total_revenue: Decimal
    total_orders: int
    completed_orders: int
    abandoned_orders: int
    total_customers: int
    average_order_value: Decimal
    abandoned_cart_value: Decimal
    conversion_rate: Decimal
    payment_status_breakdown: list[PaymentStatusBreakdownOut]
    top_products: list[TopProductOut]
    recent_orders: list[OrderOut]


class RevenueRecoveryMetricsOut(BaseModel):
    """
    Phase 14 AI Revenue Recovery dashboard metrics -- every figure here
    is computed live from real `Payment`/`Action` rows, never
    persisted, estimated, or hard-coded. See
    app/modules/dashboard/recovery.py for the exact formulas.

    CRITICAL DISTINCTION (per the project's own rule): `recovered_revenue`
    counts ONLY payments that (a) had a real, EXECUTED `payment_recovery`
    Action against them, AND (b) are currently `authorized`/`captured`
    -- i.e. confirmed by a real Razorpay webhook. An AI recommendation,
    a preview, or a `SIMULATE`-mode action NEVER counts here, no matter
    how confident `propose_recovery_action`'s estimate was.
    """
    failed_payment_value: Decimal
    recovered_revenue: Decimal
    potential_revenue: Decimal
    recovery_rate: Decimal | None
    recoverable_payments: int
    recovery_actions_total: int
    recovery_actions_successful: int
    recovery_actions_failed: int
    recovery_action_success_rate: Decimal | None

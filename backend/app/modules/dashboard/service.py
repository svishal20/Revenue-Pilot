"""
Dashboard summary aggregation. Every figure here is computed directly
from real transactional data for the current merchant -- nothing is
estimated, attributed, or forecast (those require the detection engine
and agent, which don't exist yet).
"""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.enums import OrderStatus
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.product import Product
from app.schemas.dashboard import (
    DashboardSummaryOut,
    PaymentStatusBreakdownOut,
    TopProductOut,
)
from app.schemas.order import OrderOut


def get_dashboard_summary(db: Session, merchant_id: UUID) -> DashboardSummaryOut:
    total_revenue = db.execute(
        select(func.coalesce(func.sum(Order.total), 0))
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
    ).scalar_one()

    total_orders = db.execute(
        select(func.count()).select_from(Order).where(Order.merchant_id == merchant_id)
    ).scalar_one()

    completed_orders = db.execute(
        select(func.count()).select_from(Order)
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
    ).scalar_one()

    abandoned_orders = db.execute(
        select(func.count()).select_from(Order)
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.CART_ABANDONED)
    ).scalar_one()

    total_customers = db.execute(
        select(func.count()).select_from(Customer).where(Customer.merchant_id == merchant_id)
    ).scalar_one()

    average_order_value = db.execute(
        select(func.coalesce(func.avg(Order.total), 0))
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
    ).scalar_one()

    abandoned_cart_value = db.execute(
        select(func.coalesce(func.sum(Order.total), 0))
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.CART_ABANDONED)
    ).scalar_one()

    denom = completed_orders + abandoned_orders
    conversion_rate = (Decimal(completed_orders) / Decimal(denom) * 100) if denom > 0 else Decimal("0")

    payment_rows = db.execute(
        select(Payment.status, func.count())
        .where(Payment.merchant_id == merchant_id)
        .group_by(Payment.status)
    ).all()
    payment_status_breakdown = [
        PaymentStatusBreakdownOut(status=status.value if hasattr(status, "value") else str(status), count=count)
        for status, count in payment_rows
    ]

    top_product_rows = db.execute(
        select(
            Product.id, Product.name,
            func.sum(OrderItem.quantity).label("qty"),
            func.sum(OrderItem.line_total).label("revenue"),
        )
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID)
        .group_by(Product.id, Product.name)
        .order_by(func.sum(OrderItem.line_total).desc())
        .limit(5)
    ).all()
    top_products = [
        TopProductOut(product_id=pid, name=name, quantity_sold=qty, revenue=revenue)
        for pid, name, qty, revenue in top_product_rows
    ]

    recent_order_rows = db.execute(
        select(Order).where(Order.merchant_id == merchant_id).order_by(Order.created_at.desc()).limit(10)
    ).scalars().all()
    recent_orders = [OrderOut.model_validate(o) for o in recent_order_rows]

    return DashboardSummaryOut(
        total_revenue=total_revenue,
        total_orders=total_orders,
        completed_orders=completed_orders,
        abandoned_orders=abandoned_orders,
        total_customers=total_customers,
        average_order_value=Decimal(average_order_value).quantize(Decimal("0.01")),
        abandoned_cart_value=abandoned_cart_value,
        conversion_rate=conversion_rate.quantize(Decimal("0.01")),
        payment_status_breakdown=payment_status_breakdown,
        top_products=top_products,
        recent_orders=recent_orders,
    )

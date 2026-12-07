"""Product analytics -- pure SQL aggregation."""
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import OrderStatus, RelationType
from app.models.order import Order, OrderItem
from app.models.product import Product, ProductRelation
from app.modules.analytics.periods import ResolvedPeriod

DEFAULT_TOP_N = 10


def _period_product_revenue_query(merchant_id: UUID, period: ResolvedPeriod):
    return (
        select(
            Product.id, Product.name, Product.category,
            func.sum(OrderItem.quantity).label("units"),
            func.sum(OrderItem.line_total).label("revenue"),
        )
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
        .group_by(Product.id, Product.name, Product.category)
    )


def get_top_products_by_revenue(db: Session, merchant_id: UUID, period: ResolvedPeriod, limit: int = DEFAULT_TOP_N) -> list[dict]:
    rows = db.execute(
        _period_product_revenue_query(merchant_id, period).order_by(func.sum(OrderItem.line_total).desc()).limit(limit)
    ).all()
    return [
        {"product_id": pid, "name": name, "category": cat, "units_sold": units, "revenue": Decimal(rev)}
        for pid, name, cat, units, rev in rows
    ]


def get_top_products_by_units(db: Session, merchant_id: UUID, period: ResolvedPeriod, limit: int = DEFAULT_TOP_N) -> list[dict]:
    rows = db.execute(
        _period_product_revenue_query(merchant_id, period).order_by(func.sum(OrderItem.quantity).desc()).limit(limit)
    ).all()
    return [
        {"product_id": pid, "name": name, "category": cat, "units_sold": units, "revenue": Decimal(rev)}
        for pid, name, cat, units, rev in rows
    ]


def get_lowest_performing_products(db: Session, merchant_id: UUID, period: ResolvedPeriod, limit: int = DEFAULT_TOP_N) -> list[dict]:
    """
    Only considers products with at least one sale in the period (an
    inner-join aggregate naturally excludes zero-sale products) --
    "lowest among products that sold something", not "products that
    never sold", which would just be a long tie at zero and uninformative.
    """
    rows = db.execute(
        _period_product_revenue_query(merchant_id, period).order_by(func.sum(OrderItem.line_total).asc()).limit(limit)
    ).all()
    return [
        {"product_id": pid, "name": name, "category": cat, "units_sold": units, "revenue": Decimal(rev)}
        for pid, name, cat, units, rev in rows
    ]


def get_product_contribution(db: Session, merchant_id: UUID, period: ResolvedPeriod, limit: int = DEFAULT_TOP_N) -> list[dict]:
    top = get_top_products_by_revenue(db, merchant_id, period, limit=limit)
    total_row = db.execute(
        select(func.coalesce(func.sum(Order.total), 0)).where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
    ).scalar_one()
    total_revenue = Decimal(total_row)
    result = []
    for p in top:
        contribution_pct = (
            (p["revenue"] / total_revenue * 100).quantize(Decimal("0.01")) if total_revenue > 0 else Decimal("0")
        )
        result.append({**p, "contribution_percent": contribution_pct})
    return result


def get_average_selling_price(db: Session, merchant_id: UUID, period: ResolvedPeriod) -> Decimal:
    total_qty, total_rev = db.execute(
        select(func.coalesce(func.sum(OrderItem.quantity), 0), func.coalesce(func.sum(OrderItem.line_total), 0))
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.start, Order.created_at <= period.end,
        )
    ).one()
    if total_qty == 0:
        return Decimal("0.00")
    return (Decimal(total_rev) / Decimal(total_qty)).quantize(Decimal("0.01"))


def get_product_revenue_trend(db: Session, merchant_id: UUID, period: ResolvedPeriod, product_ids: list[UUID]) -> dict[str, list[dict]]:
    """Daily revenue series per product id, bounded to the given (small) product id list."""
    if not product_ids:
        return {}
    bucket = func.date_trunc("day", Order.created_at)
    rows = db.execute(
        select(OrderItem.product_id, bucket.label("bucket"), func.sum(OrderItem.line_total))
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            Order.created_at >= period.start, Order.created_at <= period.end,
            OrderItem.product_id.in_(product_ids),
        )
        .group_by(OrderItem.product_id, bucket)
        .order_by(bucket)
    ).all()
    trend: dict[str, list[dict]] = {}
    for pid, bucket_dt, revenue in rows:
        trend.setdefault(str(pid), []).append({"date": bucket_dt.date().isoformat(), "revenue": Decimal(revenue)})
    return trend


def get_top_cross_sell_pairs(db: Session, merchant_id: UUID, limit: int = DEFAULT_TOP_N) -> list[dict]:
    RelatedProduct = Product.__table__.alias("related_product")
    rows = db.execute(
        select(
            ProductRelation.product_id, Product.name,
            ProductRelation.related_product_id, RelatedProduct.c.name,
            ProductRelation.relation_type, ProductRelation.strength_score,
        )
        .join(Product, ProductRelation.product_id == Product.id)
        .join(RelatedProduct, ProductRelation.related_product_id == RelatedProduct.c.id)
        .where(Product.merchant_id == merchant_id, RelatedProduct.c.merchant_id == merchant_id)
        .order_by(ProductRelation.strength_score.desc())
        .limit(limit)
    ).all()
    return [
        {
            "product_id": pid, "product_name": pname,
            "related_product_id": rpid, "related_product_name": rpname,
            "relation_type": rel_type, "strength_score": Decimal(score),
        }
        for pid, pname, rpid, rpname, rel_type, score in rows
    ]

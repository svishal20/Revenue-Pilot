"""Product data access, scoped by merchant_id."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.models.enums import OrderStatus

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.product import Product, ProductRelation
from app.schemas.common import PaginationParams
from app.schemas.product import ProductPerformanceOut


def list_products(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    search: str | None = None,
    category: str | None = None,
) -> tuple[list[Product], int]:
    conditions = [Product.merchant_id == merchant_id]
    if search:
        conditions.append(Product.name.ilike(f"%{search}%"))
    if category:
        conditions.append(Product.category == category)

    total = db.execute(select(func.count()).select_from(Product).where(*conditions)).scalar_one()
    stmt = (
        select(Product)
        .where(*conditions)
        .order_by(Product.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_product(db: Session, merchant_id: UUID, product_id: UUID) -> Product | None:
    stmt = select(Product).where(Product.merchant_id == merchant_id, Product.id == product_id)
    return db.execute(stmt).scalar_one_or_none()


def get_product_performance(db: Session, merchant_id: UUID, product_id: UUID) -> ProductPerformanceOut | None:
    """Caller must already have verified the product belongs to this merchant."""
    now = datetime.now(timezone.utc)
    thirty_days_ago = now - timedelta(days=30)
    sixty_days_ago = now - timedelta(days=60)

    totals = db.execute(
        select(
            func.coalesce(func.sum(OrderItem.quantity), 0),
            func.coalesce(func.sum(OrderItem.line_total), 0),
            func.count(func.distinct(OrderItem.order_id)),
        )
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .where(Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID, OrderItem.product_id == product_id)
    ).one()
    total_qty, total_revenue, order_count = totals

    orders_last_30 = db.execute(
        select(func.count(func.distinct(OrderItem.order_id)))
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            OrderItem.product_id == product_id, Order.created_at >= thirty_days_ago,
        )
    ).scalar_one()

    orders_prior_30 = db.execute(
        select(func.count(func.distinct(OrderItem.order_id)))
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .where(
            Order.merchant_id == merchant_id, Order.status == OrderStatus.PAID,
            OrderItem.product_id == product_id,
            Order.created_at >= sixty_days_ago, Order.created_at < thirty_days_ago,
        )
    ).scalar_one()

    return ProductPerformanceOut(
        product_id=product_id,
        total_quantity_sold=total_qty,
        total_revenue=total_revenue,
        order_count=order_count,
        orders_last_30_days=orders_last_30,
        orders_prior_30_days=orders_prior_30,
    )


def list_related_products(db: Session, merchant_id: UUID, product_id: UUID) -> list[ProductRelation]:
    """
    Caller must already have verified the source product belongs to this
    merchant. product_relations has no merchant_id column of its own, so
    we additionally join+filter on the RELATED product's merchant_id --
    defense in depth against ever returning another merchant's product
    through this edge, even though today's data never creates such a row.
    """
    stmt = (
        select(ProductRelation)
        .join(Product, ProductRelation.related_product_id == Product.id)
        .where(ProductRelation.product_id == product_id, Product.merchant_id == merchant_id)
        .options(selectinload(ProductRelation.related_product))
        .order_by(ProductRelation.strength_score.desc())
    )
    return list(db.execute(stmt).scalars().all())

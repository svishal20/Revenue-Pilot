"""Order data access, scoped by merchant_id."""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import OrderStatus
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.schemas.common import PaginationParams


def list_orders(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    status: OrderStatus | None = None,
    customer_id: UUID | None = None,
) -> tuple[list[Order], int]:
    conditions = [Order.merchant_id == merchant_id]
    if status:
        conditions.append(Order.status == status)
    if customer_id:
        conditions.append(Order.customer_id == customer_id)

    total = db.execute(select(func.count()).select_from(Order).where(*conditions)).scalar_one()
    stmt = (
        select(Order)
        .where(*conditions)
        .order_by(Order.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_order_detail(db: Session, merchant_id: UUID, order_id: UUID) -> tuple[Order | None, Payment | None]:
    stmt = (
        select(Order)
        .where(Order.merchant_id == merchant_id, Order.id == order_id)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
    )
    order = db.execute(stmt).scalar_one_or_none()
    if order is None:
        return None, None

    payment = db.execute(
        select(Payment).where(Payment.order_id == order_id).order_by(Payment.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    return order, payment

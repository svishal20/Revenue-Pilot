"""
Customer data access. Every query is filtered by merchant_id from the
CurrentMerchant dependency -- never by any client-supplied identifier --
which is what actually enforces multi-tenant isolation for this domain.
"""
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.order import Order
from app.schemas.common import PaginationParams


def list_customers(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    search: str | None = None,
    segment: str | None = None,
) -> tuple[list[Customer], int]:
    conditions = [Customer.merchant_id == merchant_id]
    if search:
        pattern = f"%{search}%"
        conditions.append(or_(Customer.name.ilike(pattern), Customer.email.ilike(pattern)))
    if segment:
        conditions.append(Customer.segment == segment)

    total = db.execute(select(func.count()).select_from(Customer).where(*conditions)).scalar_one()
    stmt = (
        select(Customer)
        .where(*conditions)
        .order_by(Customer.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_customer(db: Session, merchant_id: UUID, customer_id: UUID) -> Customer | None:
    stmt = select(Customer).where(Customer.merchant_id == merchant_id, Customer.id == customer_id)
    return db.execute(stmt).scalar_one_or_none()


def list_customer_orders(
    db: Session, merchant_id: UUID, customer_id: UUID, pagination: PaginationParams
) -> tuple[list[Order], int]:
    """Caller must already have verified the customer belongs to this merchant."""
    conditions = [Order.merchant_id == merchant_id, Order.customer_id == customer_id]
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

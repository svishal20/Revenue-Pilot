from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import CustomerSegment
from app.modules.customers import service
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params
from app.schemas.customer import CustomerDetailOut, CustomerOut
from app.schemas.order import OrderOut

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("", response_model=Page[CustomerOut])
def list_customers(
    search: str | None = Query(None, description="Matches customer name or email (case-insensitive)"),
    segment: CustomerSegment | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_customers(db, merchant.id, pagination, search=search, segment=segment)
    return Page[CustomerOut](
        items=[CustomerOut.model_validate(c) for c in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/{customer_id}", response_model=CustomerDetailOut)
def get_customer(
    customer_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    customer = service.get_customer(db, merchant.id, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")
    return CustomerDetailOut.model_validate(customer)


@router.get("/{customer_id}/orders", response_model=Page[OrderOut])
def list_customer_orders(
    customer_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    # Verify the customer belongs to this merchant BEFORE returning any
    # order data -- this is what stops a request for another merchant's
    # customer id from leaking that customer's order history.
    customer = service.get_customer(db, merchant.id, customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")

    items, total = service.list_customer_orders(db, merchant.id, customer_id, pagination)
    return Page[OrderOut](
        items=[OrderOut.model_validate(o) for o in items],
        meta=build_page_meta(total, pagination),
    )

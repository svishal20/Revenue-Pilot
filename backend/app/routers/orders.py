from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import OrderStatus
from app.modules.orders import service
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params
from app.schemas.order import OrderDetailOut, OrderItemOut, OrderOut

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("", response_model=Page[OrderOut])
def list_orders(
    status: OrderStatus | None = Query(None),
    customer_id: UUID | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_orders(db, merchant.id, pagination, status=status, customer_id=customer_id)
    return Page[OrderOut](
        items=[OrderOut.model_validate(o) for o in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/{order_id}", response_model=OrderDetailOut)
def get_order(
    order_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    order, payment = service.get_order_detail(db, merchant.id, order_id)
    if order is None:
        raise NotFoundError("Order not found")

    items = [
        OrderItemOut(
            id=item.id, product_id=item.product_id, product_name=item.product.name,
            quantity=item.quantity, unit_price=item.unit_price, line_total=item.line_total,
        )
        for item in order.items
    ]
    order_data = OrderOut.model_validate(order).model_dump()
    detail = OrderDetailOut(
        **order_data,
        items=items,
        payment_status=payment.status.value if payment else None,
    )
    return detail

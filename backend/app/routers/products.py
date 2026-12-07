from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.modules.products import service
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params
from app.schemas.product import ProductOut, ProductPerformanceOut, RelatedProductOut

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("", response_model=Page[ProductOut])
def list_products(
    search: str | None = Query(None, description="Matches product name (case-insensitive)"),
    category: str | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_products(db, merchant.id, pagination, search=search, category=category)
    return Page[ProductOut](
        items=[ProductOut.model_validate(p) for p in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/{product_id}", response_model=ProductOut)
def get_product(
    product_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    product = service.get_product(db, merchant.id, product_id)
    if product is None:
        raise NotFoundError("Product not found")
    return ProductOut.model_validate(product)


@router.get("/{product_id}/performance", response_model=ProductPerformanceOut)
def get_product_performance(
    product_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    product = service.get_product(db, merchant.id, product_id)
    if product is None:
        raise NotFoundError("Product not found")
    return service.get_product_performance(db, merchant.id, product_id)


@router.get("/{product_id}/related", response_model=list[RelatedProductOut])
def list_related_products(
    product_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    product = service.get_product(db, merchant.id, product_id)
    if product is None:
        raise NotFoundError("Product not found")

    relations = service.list_related_products(db, merchant.id, product_id)
    return [
        RelatedProductOut(
            product=ProductOut.model_validate(r.related_product),
            relation_type=r.relation_type,
            strength_score=r.strength_score,
        )
        for r in relations
    ]

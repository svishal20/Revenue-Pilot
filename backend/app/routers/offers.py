from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.modules.offers import service
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params
from app.schemas.offer import OfferOut

router = APIRouter(prefix="/api/offers", tags=["offers"])


@router.get("", response_model=Page[OfferOut])
def list_offers(
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    items, total = service.list_offers(db, merchant.id, pagination)
    return Page[OfferOut](
        items=[OfferOut.model_validate(o) for o in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/{offer_id}", response_model=OfferOut)
def get_offer(
    offer_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    offer = service.get_offer(db, merchant.id, offer_id)
    if offer is None:
        raise NotFoundError("Offer not found")
    return OfferOut.model_validate(offer)

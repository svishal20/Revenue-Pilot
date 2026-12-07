"""Offer data access, scoped by merchant_id."""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.campaign import Offer
from app.schemas.common import PaginationParams


def list_offers(db: Session, merchant_id: UUID, pagination: PaginationParams) -> tuple[list[Offer], int]:
    conditions = [Offer.merchant_id == merchant_id]
    total = db.execute(select(func.count()).select_from(Offer).where(*conditions)).scalar_one()
    stmt = (
        select(Offer)
        .where(*conditions)
        .order_by(Offer.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_offer(db: Session, merchant_id: UUID, offer_id: UUID) -> Offer | None:
    stmt = select(Offer).where(Offer.merchant_id == merchant_id, Offer.id == offer_id)
    return db.execute(stmt).scalar_one_or_none()

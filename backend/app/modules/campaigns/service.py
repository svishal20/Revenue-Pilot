"""Campaign data access, scoped by merchant_id."""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign, CampaignTarget
from app.models.enums import CampaignStatus, CampaignType
from app.schemas.common import PaginationParams


def list_campaigns(
    db: Session,
    merchant_id: UUID,
    pagination: PaginationParams,
    status: CampaignStatus | None = None,
    type: CampaignType | None = None,
) -> tuple[list[Campaign], int]:
    conditions = [Campaign.merchant_id == merchant_id]
    if status:
        conditions.append(Campaign.status == status)
    if type:
        conditions.append(Campaign.type == type)

    total = db.execute(select(func.count()).select_from(Campaign).where(*conditions)).scalar_one()
    stmt = (
        select(Campaign)
        .where(*conditions)
        .order_by(Campaign.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total


def get_campaign(db: Session, merchant_id: UUID, campaign_id: UUID) -> Campaign | None:
    stmt = select(Campaign).where(Campaign.merchant_id == merchant_id, Campaign.id == campaign_id)
    return db.execute(stmt).scalar_one_or_none()


def list_campaign_targets(
    db: Session, campaign_id: UUID, pagination: PaginationParams
) -> tuple[list[CampaignTarget], int]:
    """Caller must already have verified the campaign belongs to this merchant."""
    conditions = [CampaignTarget.campaign_id == campaign_id]
    total = db.execute(select(func.count()).select_from(CampaignTarget).where(*conditions)).scalar_one()
    stmt = (
        select(CampaignTarget)
        .where(*conditions)
        .order_by(CampaignTarget.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    items = list(db.execute(stmt).scalars().all())
    return items, total

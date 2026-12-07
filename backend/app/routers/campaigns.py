from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.demo_auth import CurrentMerchant, get_current_merchant
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import CampaignStatus, CampaignType
from app.modules.campaigns import service
from app.schemas.campaign import CampaignOut, CampaignTargetOut
from app.schemas.common import Page, PaginationParams, build_page_meta, pagination_params

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])


@router.get("", response_model=Page[CampaignOut])
def list_campaigns(
    status: CampaignStatus | None = Query(None),
    type: CampaignType | None = Query(None),
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    """No campaign execution happens here -- this is read-only history/status."""
    items, total = service.list_campaigns(db, merchant.id, pagination, status=status, type=type)
    return Page[CampaignOut](
        items=[CampaignOut.model_validate(c) for c in items],
        meta=build_page_meta(total, pagination),
    )


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
):
    campaign = service.get_campaign(db, merchant.id, campaign_id)
    if campaign is None:
        raise NotFoundError("Campaign not found")
    return CampaignOut.model_validate(campaign)


@router.get("/{campaign_id}/targets", response_model=Page[CampaignTargetOut])
def list_campaign_targets(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    merchant: CurrentMerchant = Depends(get_current_merchant),
    pagination: PaginationParams = Depends(pagination_params),
):
    # Verify the campaign belongs to this merchant before returning targets.
    campaign = service.get_campaign(db, merchant.id, campaign_id)
    if campaign is None:
        raise NotFoundError("Campaign not found")

    items, total = service.list_campaign_targets(db, campaign_id, pagination)
    return Page[CampaignTargetOut](
        items=[CampaignTargetOut.model_validate(t) for t in items],
        meta=build_page_meta(total, pagination),
    )
